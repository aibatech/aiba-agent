"""Exact-attempt remote reconciliation; never replays submission."""
import base64
import hashlib
import json
import time
import re
from operations.maintenance import ProfileLease
from supervision.database import connect
from supervision.review import ReviewLifecycle


class RemoteExecution(ReviewLifecycle):
    def bind_receipt(self, owner, workspace, assignment_id, attempt, remote_id, evidence, adapter):
        """Owner-reviewed correlation after a lost Hermes creation acknowledgement.

        Only a GET follows this operation. A supplied run ID never proves task success.
        """
        if getattr(adapter,'binding',{}).get('protocol')!='hermes-runs-v1':raise ValueError('Documented Hermes run contract required')
        _,_,state=self._remote_operation(owner,workspace,assignment_id,attempt,adapter)
        if state!='unknown' or not isinstance(evidence,str) or not 1<=len(evidence)<=2000:
            raise ValueError('Unknown exact attempt and owner-reviewed external receipt required')
        if not isinstance(remote_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,200}',remote_id):raise ValueError('Bounded run identity required')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('''UPDATE workforce_operations SET remote_id=?,evidence=? WHERE owner=? AND workspace=?
                AND assignment_id=? AND attempt=? AND remote_id=? AND EXISTS
                (SELECT 1 FROM workforce_attempts t WHERE t.token=? AND t.state='unknown')''',
                (remote_id,json.dumps({'source':'owner_reviewed_correlation','observed_at':time.time(),'record':evidence}),owner,workspace,assignment_id,attempt,attempt,attempt)).rowcount:
                raise ValueError('Correlation changed or attempt resolved; inspect the exact operation')
        return {'remote_id':remote_id,'status':'unknown','next':'Reconcile with GET; deliverable verification remains required'}

    def _record_remote_id(self, owner, workspace, aid, attempt, remote_id):
        if not isinstance(remote_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,200}',remote_id):
            raise ValueError('Bounded remote operation identity required')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            changed=db.execute('''UPDATE workforce_operations SET remote_id=? WHERE owner=? AND workspace=?
                AND assignment_id=? AND attempt=? AND remote_id=?''',(remote_id,owner,workspace,aid,attempt,attempt)).rowcount
            if not changed:raise ValueError('Remote identity already bound or attempt unavailable')

    def _progress(self, owner, workspace, aid, attempt, result):
        if result.get('id')!=attempt or result.get('state') not in {'acknowledged','in_progress','cancellation_requested'}:
            raise ValueError('Exact progress identity required')
        with connect(self.path) as db:
            previous=db.execute('SELECT evidence FROM workforce_operations WHERE attempt=?',(attempt,)).fetchone()
            activity={k:v for k,v in json.loads(previous[0] or '{}').items() if k in {'activity_event','activity_observed_at'}} if previous else {}
            if result.get('activity_event') in {'tool.started','tool.completed','subagent.start','subagent.complete'}:
                activity={'activity_event':result['activity_event'],'activity_observed_at':time.time()}
            db.execute('UPDATE workforce_operations SET evidence=? WHERE owner=? AND workspace=? AND assignment_id=? AND attempt=?',
                       (json.dumps({**activity,'id':attempt,'state':result['state'],'observed_at':time.time(),'source':'agent_reported'}),owner,workspace,aid,attempt))

    @staticmethod
    def _normalize_remote(remote_id, attempt, result):
        if not isinstance(result,dict) or result.get('id')!=remote_id:
            raise ValueError('Remote identity mismatch')
        return {**result,'id':attempt}

    def _init_execution(self, db):
        db.execute('''CREATE TABLE IF NOT EXISTS workforce_operations(
            owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
            attempt TEXT NOT NULL,remote_id TEXT NOT NULL,binding TEXT NOT NULL,
            cancellation TEXT NOT NULL DEFAULT 'not_requested',evidence TEXT,
            actual_cost INTEGER,PRIMARY KEY(owner,workspace,assignment_id,attempt))''')
        if 'producer' not in {r[1] for r in db.execute('PRAGMA table_info(workforce_operations)')}:
            db.execute('ALTER TABLE workforce_operations ADD COLUMN producer TEXT')

        if 'producer_generation' not in {r[1] for r in db.execute('PRAGMA table_info(workforce_operations)')}:
            db.execute('ALTER TABLE workforce_operations ADD COLUMN producer_generation INTEGER')

    def _remote_operation(self, owner, workspace, aid, attempt, adapter):
        with connect(self.path) as db:
            row=db.execute('''SELECT o.remote_id,o.binding,t.state FROM workforce_operations o
                JOIN workforce_attempts t ON o.owner=t.owner AND o.workspace=t.workspace
                AND o.assignment_id=t.assignment_id AND o.attempt=t.token
                WHERE o.owner=? AND o.workspace=? AND o.assignment_id=? AND o.attempt=?''',
                (owner,workspace,aid,attempt)).fetchone()
        if not row: raise ValueError('Exact current remote operation required')
        if json.loads(row[1])!=getattr(adapter,'binding',None): raise PermissionError('Reviewed destination required')
        return row

    def reconcile(self, owner, workspace, assignment_id, attempt, adapter):
        with ProfileLease(self.path.parent,runtime=True):
            remote_id,_,state=self._remote_operation(owner,workspace,assignment_id,attempt,adapter)
            if state not in {'unknown','in_progress','cancellation_requested'}:
                raise ValueError('Only unresolved operations may reconcile')
            if not callable(getattr(adapter,'status',None)):
                return {'status':state,'reconciliation':'unsupported'}
            try:
                result=self._normalize_remote(remote_id,attempt,adapter.status(remote_id))
                return self._apply_remote(owner,workspace,assignment_id,attempt,result)
            except NotImplementedError:
                return {'status':state,'reconciliation':'unsupported'}
            except (ValueError,RuntimeError,TimeoutError,OSError):
                return {'status':state,'reconciliation':'unknown'}

    def cancel(self, owner, workspace, assignment_id, attempt, adapter):
        """Explicit authorized cancellation; acknowledgement is separate evidence."""
        with ProfileLease(self.path.parent,runtime=True):
            remote_id,_,state=self._remote_operation(owner,workspace,assignment_id,attempt,adapter)
            if state not in {'unknown','in_progress','cancellation_requested'}: raise ValueError('Unresolved remote operation required')
            with connect(self.path) as db:
                db.execute('BEGIN IMMEDIATE')
                existing=db.execute("SELECT cancellation FROM workforce_operations WHERE attempt=?",(attempt,)).fetchone()
                if existing and existing[0]!='not_requested':
                    return {'status':'cancellation_requested','cancellation':existing[0]}
                changed=db.execute("UPDATE workforce_attempts SET state='cancellation_requested' WHERE token=? AND state IN ('unknown','in_progress','cancellation_requested')",(attempt,)).rowcount
                if not changed: raise ValueError('Operation already resolved')
                db.execute("UPDATE workforce_assignments SET status='cancellation_requested' WHERE owner=? AND workspace=? AND id=?",(owner,workspace,assignment_id))
                db.execute("UPDATE workforce_operations SET cancellation='requested' WHERE attempt=?",(attempt,))
            if not callable(getattr(adapter,'cancel',None)):
                result={'status':'cancellation_requested','cancellation':'unsupported'}
            else:
                try:
                    response=self._normalize_remote(remote_id,attempt,adapter.cancel(remote_id))
                    result=self._apply_remote(owner,workspace,assignment_id,attempt,response)
                    result['cancellation']='confirmed' if result['status']=='cancelled' else ('completed_before_confirmation' if result.get('remote_state')=='completed' else 'requested')
                except NotImplementedError:
                    result={'status':'cancellation_requested','cancellation':'unsupported'}
                except (ValueError,RuntimeError,TimeoutError,OSError):
                    result={'status':'cancellation_requested','cancellation':'unknown'}
            with connect(self.path) as db:
                db.execute("UPDATE workforce_operations SET cancellation=? WHERE attempt=? AND cancellation='requested'",(result['cancellation'],attempt))
            return result

    def _apply_remote(self, owner, workspace, aid, attempt, result):
        if not isinstance(result,dict) or result.get('id')!=attempt: raise ValueError('Remote identity mismatch')
        remote_state=result.get('state')
        if remote_state not in {'acknowledged','in_progress','completed','failed','cancelled','cancellation_requested','unknown'}:
            raise ValueError('Unknown remote outcome')
        artifact=None
        if remote_state=='completed':
            encoded=result.get('artifact_base64')
            if not isinstance(encoded,str) or len(encoded)>1398104: raise ValueError('Bounded completed evidence required')
            artifact=base64.b64decode(encoded,validate=True)
            if len(artifact)>1024*1024: raise ValueError('Artifact exceeds limit')
        cost=result.get('actual_cost_cents')
        if cost is not None and (type(cost) is not int or not 0<=cost<=10**9): raise ValueError('Invalid cost evidence')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('''SELECT t.state,a.agent_id,c.sha256 FROM workforce_attempts t
                JOIN workforce_assignments a ON t.owner=a.owner AND t.workspace=a.workspace AND t.assignment_id=a.id
                JOIN workforce_contracts c ON t.owner=c.owner AND t.workspace=c.workspace AND t.assignment_id=c.assignment_id
                WHERE t.owner=? AND t.workspace=? AND t.assignment_id=? AND t.token=?''',(owner,workspace,aid,attempt)).fetchone()
            if not row or row[0] not in {'unknown','in_progress','cancellation_requested'}: raise ValueError('Stale remote result')
            # A lost response cannot establish cancellation. Only terminal evidence does.
            state=row[0]
            if remote_state=='completed' and artifact is not None:
                permitted=db.execute("""SELECT 1 FROM workforce_operations o JOIN workforce_agents g
                    ON (g.owner,g.workspace,g.id)=(o.owner,o.workspace,o.producer)
                    WHERE o.attempt=? AND g.enabled=1 AND g.generation=o.producer_generation""",(attempt,)).fetchone()
                if not permitted:
                    return {'status':state,'reconciliation':'authorization_changed'}
                state='awaiting_review' if row[2]=='owner_review' else ('verified_complete' if hashlib.sha256(artifact).hexdigest()==row[2] else 'failed')
                self._store_version(db,owner,workspace,aid,attempt,row[1],artifact,state)
            elif remote_state in {'failed','cancelled','unknown'}: state=remote_state
            db.execute('UPDATE workforce_attempts SET state=?,observed_hash=? WHERE token=?',(state,hashlib.sha256(artifact).hexdigest() if artifact is not None else None,attempt))
            db.execute('UPDATE workforce_assignments SET status=? WHERE owner=? AND workspace=? AND id=?',(state,owner,workspace,aid))
            evidence=json.dumps({'id':attempt,'state':remote_state,'observed_at':time.time()})
            db.execute('UPDATE workforce_operations SET evidence=?,actual_cost=?,cancellation=CASE WHEN ?=\'cancelled\' THEN \'confirmed\' ELSE cancellation END WHERE attempt=?',(evidence,cost,remote_state,attempt))
        return {'status':state,'remote_state':remote_state,'outcome_evidence':self.outcome(owner,workspace,aid),'cost':'unknown' if cost is None else 'agent_reported','actual_cost_cents':cost}
