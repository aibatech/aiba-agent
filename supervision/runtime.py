"""Durable, fail-closed supervisory dispatch and exact artifact verification.

Adapters are trusted installed code. External outputs remain untrusted. This
runtime never treats external completion flags as verification evidence.
"""
from __future__ import annotations
from copy import deepcopy
import base64
import hashlib
import json
import math
import time
import uuid
from threading import Event
from typing import Protocol
from approvals.manager import ApprovalManager
from operations.maintenance import ProfileLease
from supervision.database import connect
from supervision.assignments import AssignmentStore
from supervision.execution import RemoteExecution
from supervision.coordination import Coordination
from supervision.adapters import AgentTerminalError

class AssignmentAdapter(Protocol):
    def submit(self, assignment: dict, *, idempotency_key: str, timeout_seconds: float) -> bytes:
        """Return a bounded artifact. Implement timeout and destination deduplication."""
        ...

class Supervisor(RemoteExecution, Coordination):
    def __init__(self, assignments: AssignmentStore, approvals: ApprovalManager, dispatch_guard=None):
        self.assignments=assignments; self.path=assignments.path; self.approvals=approvals
        self.dispatch_guard=dispatch_guard
        with connect(self.path) as db:
            self._init_reviews(db)
            self._init_execution(db)
            self._init_coordination(db)
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_artifacts(
                owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
                sha256 TEXT NOT NULL,content BLOB NOT NULL,PRIMARY KEY(owner,workspace,assignment_id))''')
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_deadlines(
                owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
                deadline REAL NOT NULL,PRIMARY KEY(owner,workspace,assignment_id))''')
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_alerts(
                owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
                kind TEXT NOT NULL,state TEXT NOT NULL,first_seen REAL NOT NULL,last_seen REAL NOT NULL,
                PRIMARY KEY(owner,workspace,assignment_id,kind))''')
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_policy(
                owner TEXT NOT NULL,workspace TEXT NOT NULL,authority INTEGER NOT NULL,
                budget INTEGER NOT NULL,committed INTEGER NOT NULL DEFAULT 0,
                stopped INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(owner,workspace))''')
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_contracts(
                owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
                sha256 TEXT NOT NULL,max_cost INTEGER NOT NULL,timeout REAL NOT NULL,
                PRIMARY KEY(owner,workspace,assignment_id))''')
            if 'binding' not in {r[1] for r in db.execute('PRAGMA table_info(workforce_contracts)')}:
                db.execute('ALTER TABLE workforce_contracts ADD COLUMN binding TEXT')
            if 'operation_class' not in {r[1] for r in db.execute('PRAGMA table_info(workforce_contracts)')}:
                db.execute("ALTER TABLE workforce_contracts ADD COLUMN operation_class TEXT NOT NULL DEFAULT 'external_effects'")
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_attempt_history(
                owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
                token TEXT PRIMARY KEY,state TEXT NOT NULL,started REAL NOT NULL,deadline REAL NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_attempts(
                owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
                token TEXT NOT NULL,state TEXT NOT NULL,started REAL NOT NULL,
                deadline REAL NOT NULL,observed_hash TEXT,
                PRIMARY KEY(owner,workspace,assignment_id))''')

    def policy(self, owner, workspace, authority=1, budget_cents=0, stopped=False):
        """Trusted owner administration only, never a model or external-agent tool."""
        self.assignments.workforce._scope(owner,workspace)
        if type(authority) is not int or not 1<=authority<=5 or type(budget_cents) is not int or not 0<=budget_cents<=10**9 or type(stopped) is not bool:
            raise ValueError('Invalid authority/budget policy')
        with connect(self.path) as db:
            db.execute('INSERT INTO workforce_policy(owner,workspace,authority,budget,stopped) VALUES(?,?,?,?,?) ON CONFLICT(owner,workspace) DO UPDATE SET authority=excluded.authority,budget=excluded.budget,stopped=excluded.stopped',
                       (owner,workspace,authority,budget_cents,int(stopped)))

    def contract(self, owner, workspace, assignment_id, expected_sha256, max_cost_cents=0, timeout_seconds=30, adapter_binding=None, review_mode=False, operation_class='external_effects'):
        """Owner-reviewed exact artifact contract, covering ALL assignment criteria.

        Use only when the complete expected deliverable is known. Open-ended
        deliverables require other verifiers, and cannot use this contract.
        """
        if type(review_mode) is not bool: raise ValueError('Explicit review mode required')
        if operation_class not in {'artifact_only','external_effects'}:raise ValueError('Owner-reviewed operation class required')
        if review_mode: expected_sha256='owner_review'
        elif not isinstance(expected_sha256,str) or len(expected_sha256)!=64 or any(c not in '0123456789abcdef' for c in expected_sha256):
            raise ValueError('Expected SHA256 required')
        if type(max_cost_cents) is not int or not 0<=max_cost_cents<=10**9 or not isinstance(timeout_seconds,(int,float)) or not math.isfinite(timeout_seconds) or not 0<timeout_seconds<=300:
            raise ValueError('Bounded cost and timeout required')
        binding=None if adapter_binding is None else json.dumps(adapter_binding,sort_keys=True,allow_nan=False)
        if binding is not None and (not isinstance(adapter_binding,dict) or len(binding)>4000): raise ValueError('Bounded adapter binding required')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT status FROM workforce_assignments WHERE owner=? AND workspace=? AND id=?',(owner,workspace,assignment_id)).fetchone()
            if not row or row[0]!='assigned': raise ValueError('Unstarted owned assignment required')
            db.execute('INSERT INTO workforce_contracts(owner,workspace,assignment_id,sha256,max_cost,timeout,binding,operation_class) VALUES(?,?,?,?,?,?,?,?)',(owner,workspace,assignment_id,expected_sha256,max_cost_cents,timeout_seconds,binding,operation_class))

    def operation(self, owner, workspace, assignment_id):
        item=next((a for a in self.assignments.list(owner,workspace) if a['id']==assignment_id),None)
        with connect(self.path) as db:
            contract=db.execute('SELECT sha256,max_cost,timeout,binding,operation_class FROM workforce_contracts WHERE owner=? AND workspace=? AND assignment_id=?',(owner,workspace,assignment_id)).fetchone()
        if not item or not contract: raise ValueError('Assignment and reviewed contract required')
        with connect(self.path) as db:
            evidence=[]
            for dependency in item['dependencies']:
                row=db.execute('''SELECT v.sha256,v.version,v.attempt FROM workforce_versions v JOIN workforce_reviews r ON v.owner=r.owner AND v.workspace=r.workspace AND v.assignment_id=r.assignment_id AND v.version=r.version AND v.sha256=r.sha256 AND v.attempt=r.attempt WHERE v.owner=? AND v.workspace=? AND v.assignment_id=? AND r.decision='accepted' ORDER BY v.version DESC LIMIT 1''',(owner,workspace,dependency)).fetchone()
                if row: evidence.append({'assignment_id':dependency,'sha256':row[0],'version':row[1],'attempt':row[2]})
        with connect(self.path) as db:
            revision=db.execute('SELECT COUNT(*) FROM workforce_attempt_history WHERE owner=? AND workspace=? AND assignment_id=?',(owner,workspace,assignment_id)).fetchone()[0]
        with connect(self.path) as db:
            required=db.execute('SELECT capabilities FROM workforce_requirements WHERE owner=? AND workspace=? AND assignment_id=?',(owner,workspace,assignment_id)).fetchone()
        return {'operation_class':contract[4],'required_capabilities':json.loads(required[0]) if required else ['submit'],'revision':revision,'review_mode':'owner' if contract[0]=='owner_review' else 'sha256','owner':owner,'workspace':workspace,'assignment_id':assignment_id,'agent_id':item['agent_id'],
                'description':item['description'],'criteria':item['criteria'],'dependencies':item['dependencies'],
                'expected_sha256':contract[0],'max_cost_cents':contract[1],'timeout_seconds':contract[2],
                'adapter_binding':json.loads(contract[3]) if contract[3] else None,'dependency_evidence':evidence}

    def dispatch(self, owner, workspace, assignment_id, adapter: AssignmentAdapter, *, defer_unapproved=False):
        with ProfileLease(self.path.parent,runtime=True):
            return self._dispatch(owner,workspace,assignment_id,adapter,defer_unapproved=defer_unapproved)

    def _dispatch(self, owner, workspace, assignment_id, adapter: AssignmentAdapter, *, defer_unapproved=False):
        args=self.operation(owner,workspace,assignment_id)
        if self.dispatch_guard is not None and not self.dispatch_guard():raise PermissionError('Runtime management disabled')
        if getattr(adapter,'binding',None)!=args['adapter_binding']:
            raise PermissionError('Adapter destination differs from the reviewed operation')
        approved=None
        if defer_unapproved:
            if not self.eligibility(owner,workspace,assignment_id)['eligible']:return 'blocked'
            approved=self.approvals.approve_exact('supervision_dispatch',args,'Delegate this exact reviewed workforce operation')
            if not approved: return 'approval_required'
        token=uuid.uuid4().hex; stamp=time.time()
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            policy=db.execute('SELECT authority,budget,committed,stopped FROM workforce_policy WHERE owner=? AND workspace=?',(owner,workspace)).fetchone()
            if not policy or policy[0]<3 or policy[3]: raise PermissionError('Coordination authority required; emergency stop must be cleared')
            if policy[2]+args['max_cost_cents']>policy[1]: raise PermissionError('Budget reservation would exceed owner limit')
            row=db.execute('SELECT status,dependencies FROM workforce_assignments WHERE owner=? AND workspace=? AND id=?',(owner,workspace,assignment_id)).fetchone()
            if not row or row[0]!='assigned': raise ValueError('Assignment already attempted')
            revision=db.execute('SELECT COUNT(*) FROM workforce_attempt_history WHERE owner=? AND workspace=? AND assignment_id=?',(owner,workspace,assignment_id)).fetchone()[0]
            if revision!=args['revision']: raise ValueError('Stale operation revision')
            for dep in json.loads(row[1]):
                result=db.execute('SELECT status FROM workforce_assignments WHERE owner=? AND workspace=? AND id=?',(owner,workspace,dep)).fetchone()
                if not result or result[0]!='verified_complete': raise PermissionError('Dependency not independently verified')
            agent=db.execute('SELECT enabled,capabilities,generation FROM workforce_agents WHERE owner=? AND workspace=? AND id=?',(owner,workspace,args['agent_id'])).fetchone()
            if not agent or not agent[0] or 'submit' not in json.loads(agent[1]): raise PermissionError('Agent cannot accept assignments')
            eligibility=self._eligibility(db,owner,workspace,assignment_id,args['agent_id'])
            if not eligibility['eligible']: raise PermissionError('; '.join(eligibility['reasons']))
            generation=agent[2]
            db.execute("UPDATE workforce_assignments SET status='dispatching' WHERE owner=? AND workspace=? AND id=?",(owner,workspace,assignment_id))
            db.execute('INSERT INTO workforce_attempts VALUES(?,?,?,?,?,?,?,NULL)',(owner,workspace,assignment_id,token,'authorizing',stamp,stamp+args['timeout_seconds']))
            db.execute('INSERT INTO workforce_costs(owner,workspace,assignment_id,attempt,reserved) VALUES(?,?,?,?,?)',(owner,workspace,assignment_id,token,args['max_cost_cents']))
            db.execute('UPDATE workforce_policy SET committed=committed+? WHERE owner=? AND workspace=?',(args['max_cost_cents'],owner,workspace))
        # Exact approval remains mandatory at all authority levels.
        try:
            if approved is None:
                approved=self.approvals.approve_exact('supervision_dispatch',args,'Delegate reviewed assignment with bounded artifact contract')
        except Exception:
            approved=False
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            policy=db.execute('SELECT authority,stopped,budget,committed FROM workforce_policy WHERE owner=? AND workspace=?',(owner,workspace)).fetchone()
            agent=db.execute('SELECT enabled,generation FROM workforce_agents WHERE owner=? AND workspace=? AND id=?',(owner,workspace,args['agent_id'])).fetchone()
            active=db.execute("SELECT 1 FROM workforce_attempts WHERE token=? AND state='authorizing' AND deadline>?",(token,time.time())).fetchone()
            allowed=approved and policy and policy[0]>=3 and not policy[1] and policy[3]<=policy[2] and agent and agent[0] and agent[1]==generation and active and (self.dispatch_guard is None or self.dispatch_guard())
            reason='Blocked: approval, policy, deadline or agent generation changed'
            deadline=db.execute('SELECT deadline FROM workforce_deadlines WHERE owner=? AND workspace=? AND assignment_id=?',
                                (owner,workspace,assignment_id)).fetchone()
            if deadline and deadline[0]<=time.time():
                allowed=False
                reason='Assignment deadline passed before dispatch'
            outbound=deepcopy(args)
            inputs=[]
            outbound['dependency_inputs']=inputs
            if allowed:
                for evidence in args['dependency_evidence']:
                    row=db.execute("""SELECT v.content FROM workforce_versions v JOIN workforce_reviews r
                        USING(owner,workspace,assignment_id,version,attempt,sha256)
                        WHERE v.owner=? AND v.workspace=? AND v.assignment_id=? AND v.sha256=?
                        AND v.version=? AND v.attempt=? AND r.decision='accepted'""",
                        (owner,workspace,evidence['assignment_id'],evidence['sha256'],evidence['version'],evidence['attempt'])).fetchone()
                    if not row or hashlib.sha256(row[0]).hexdigest()!=evidence['sha256']:
                        break
                    inputs.append({**evidence,'artifact_base64':base64.b64encode(row[0]).decode()})
                if len(inputs)!=len(args['dependencies']):
                    allowed=False
                    reason='Accepted dependency evidence missing or changed before dispatch'
            if not allowed:
                claim=db.execute("SELECT state FROM workforce_attempts WHERE token=?",(token,)).fetchone()
                if not claim or claim[0]!='authorizing':
                    return 'blocked'
                db.execute("UPDATE workforce_attempts SET state='blocked' WHERE token=?",(token,))
                db.execute("UPDATE workforce_assignments SET status='blocked' WHERE owner=? AND workspace=? AND id=?",(owner,workspace,assignment_id))
                db.execute('UPDATE workforce_policy SET committed=committed-? WHERE owner=? AND workspace=?',(args['max_cost_cents'],owner,workspace))
                db.execute("UPDATE workforce_costs SET settled=0,evidence='Not dispatched' WHERE attempt=?",(token,))
                self._decision(db,owner,workspace,assignment_id,token,'dispatch',reason)
                return 'blocked'
            db.execute('INSERT INTO workforce_operations(owner,workspace,assignment_id,attempt,remote_id,binding,producer,producer_generation) VALUES(?,?,?,?,?,?,?,?)',(owner,workspace,assignment_id,token,token,json.dumps(args['adapter_binding'],sort_keys=True),args['agent_id'],generation))
            db.execute("UPDATE workforce_attempts SET state='in_progress' WHERE token=?",(token,))
            db.execute("UPDATE workforce_assignments SET status='in_progress' WHERE owner=? AND workspace=? AND id=?",(owner,workspace,assignment_id))
        observed=None; artifact=None
        try:
            managed=getattr(adapter,'submit_managed',None)
            if callable(managed):
                artifact=managed(outbound,idempotency_key=token,timeout_seconds=args['timeout_seconds'],
                    on_progress=lambda result:self._progress(owner,workspace,assignment_id,token,result),
                    on_remote_id=lambda remote:self._record_remote_id(owner,workspace,assignment_id,token,remote))
            else:artifact=adapter.submit(outbound,idempotency_key=token,timeout_seconds=args['timeout_seconds'])
            if not isinstance(artifact,bytes) or len(artifact)>1024*1024: raise ValueError('Invalid artifact')
            observed=hashlib.sha256(artifact).hexdigest()
            state='awaiting_review' if args['review_mode']=='owner' else ('verified_complete' if observed==args['expected_sha256'] else 'failed')
        except AgentTerminalError as exc:
            state=exc.state
        except Exception:
            state='unknown'  # No blind replay; errors and outputs may contain secrets.
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            current_agent=db.execute('SELECT enabled,generation FROM workforce_agents WHERE owner=? AND workspace=? AND id=?',(owner,workspace,args['agent_id'])).fetchone()
            policy=db.execute('SELECT stopped FROM workforce_policy WHERE owner=? AND workspace=?',(owner,workspace)).fetchone()
            if not policy or policy[0] or not current_agent or not current_agent[0] or current_agent[1]!=generation or time.time()>stamp+args['timeout_seconds']: state='unknown'
            changed=db.execute("UPDATE workforce_attempts SET state=?,observed_hash=? WHERE token=? AND state='in_progress'",(state,observed,token)).rowcount
            if changed:
                db.execute('UPDATE workforce_assignments SET status=? WHERE owner=? AND workspace=? AND id=?',(state,owner,workspace,assignment_id))
                progress=db.execute('SELECT evidence FROM workforce_operations WHERE attempt=?',(token,)).fetchone()
                activity={k:v for k,v in json.loads(progress[0] or '{}').items() if k in {'activity_event','activity_observed_at'}} if progress else {}
                db.execute('UPDATE workforce_operations SET evidence=? WHERE attempt=?',
                    (json.dumps({**activity,'id':token,'state':'completed' if artifact is not None else state,'observed_at':time.time(),'source':'agent_reported'}),token))
                self._decision(db,owner,workspace,assignment_id,token,'outcome',state)
                if observed is not None and isinstance(artifact,bytes) and state!='unknown':
                    self._store_version(db,owner,workspace,assignment_id,token,args['agent_id'],artifact,state)
        return state if changed else 'unknown'

    def recover(self, owner, workspace):
        """Expired claims become unknown, never automatically redispatched."""
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            rows=db.execute("SELECT assignment_id,token,state FROM workforce_attempts WHERE owner=? AND workspace=? AND state IN ('authorizing','in_progress') AND deadline<=?",(owner,workspace,time.time())).fetchall()
            for aid,token,previous in rows:
                state='unknown'
                reason='Expired execution: reconcile before replay'
                if previous=='authorizing':
                    # The transition to in_progress commits before adapter.submit can run.
                    state='blocked'
                    reason='Expired before dispatch: fresh owner authorization required'
                    held=db.execute('SELECT reserved FROM workforce_costs WHERE attempt=? AND settled IS NULL',(token,)).fetchone()
                    if held:
                        db.execute('UPDATE workforce_policy SET committed=committed-? WHERE owner=? AND workspace=?',(held[0],owner,workspace))
                        db.execute("UPDATE workforce_costs SET settled=0,evidence='Expired before dispatch' WHERE attempt=?",(token,))
                self._decision(db,owner,workspace,aid,token,'escalate',reason)
                db.execute('UPDATE workforce_assignments SET status=? WHERE owner=? AND workspace=? AND id=?',(state,owner,workspace,aid))
                db.execute('UPDATE workforce_attempts SET state=? WHERE token=?',(state,token))
        return len(rows)

    def emergency_stop(self, owner, workspace, adapters=None):
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT INTO workforce_policy(owner,workspace,authority,budget,stopped) VALUES(?,?,1,0,1) ON CONFLICT(owner,workspace) DO UPDATE SET stopped=1',(owner,workspace))
            rows=db.execute("SELECT t.assignment_id,t.token,a.agent_id FROM workforce_attempts t JOIN workforce_assignments a ON t.owner=a.owner AND t.workspace=a.workspace AND t.assignment_id=a.id WHERE t.owner=? AND t.workspace=? AND t.state IN ('in_progress','unknown','cancellation_requested')",(owner,workspace)).fetchall()
        outcomes=[]
        for aid,attempt,agent in rows:
            adapter=(adapters or {}).get(agent)
            if adapter is None: result={'status':'unknown','cancellation':'unsupported'}
            else:
                try: result=self.cancel(owner,workspace,aid,attempt,adapter)
                except (ValueError,PermissionError): result={'status':'unknown','cancellation':'unknown'}
            outcomes.append({'assignment_id':aid,**result})
        return {'new_dispatches':'stopped','external_cancellation':'attempted' if adapters else 'unsupported',
                'cancellations':outcomes,'possibly_active':[r['assignment_id'] for r in outcomes if r.get('status')!='cancelled']}

    def run_forever(self, owner, workspace, adapters: dict, stop: Event, interval=5, approval_inbox=None):
        with ProfileLease(self.path.parent,runtime=True):
            return self._run_forever(owner,workspace,adapters,stop,interval,approval_inbox)

    def _run_forever(self, owner, workspace, adapters: dict, stop: Event, interval=5, approval_inbox=None):
        """CLI and primary runtime share the same bounded supervision implementation."""
        from runtime.events import EventBus
        from supervision.service import SupervisionService
        if not math.isfinite(interval) or not .1<=interval<=3600:raise ValueError('Bounded polling interval required')
        service=SupervisionService(self.path,EventBus(),interval=interval,runtime=self,approval_inbox=approval_inbox,
            configured_adapters={(owner,workspace,agent):adapter for agent,adapter in adapters.items()})
        service.stop_event=stop
        try:service._run()
        finally:
            if not service.stop():raise RuntimeError('External execution still stopping; dispatch leases remain held')

    def report(self, owner, workspace):
        """Executive snapshot from recorded evidence, not agent narrative."""
        assignments=self.assignments.list(owner,workspace)
        with connect(self.path) as db:
            policy=db.execute('SELECT authority,budget,committed,stopped FROM workforce_policy WHERE owner=? AND workspace=?',(owner,workspace)).fetchone()
            objectives=db.execute('SELECT id,description,priority FROM workforce_objectives WHERE owner=? AND workspace=? ORDER BY priority,id',(owner,workspace)).fetchall()
            evidence=db.execute('SELECT assignment_id,token,state,started,deadline,observed_hash FROM workforce_attempts WHERE owner=? AND workspace=? ORDER BY started DESC LIMIT 100',(owner,workspace)).fetchall()
            costs=db.execute('SELECT assignment_id,attempt,reserved,settled FROM workforce_costs WHERE owner=? AND workspace=?',(owner,workspace)).fetchall()
            decisions=db.execute('SELECT assignment_id,attempt,kind,decision,decided FROM workforce_interventions WHERE owner=? AND workspace=? ORDER BY decided DESC LIMIT 100',(owner,workspace)).fetchall()
            targets={oid:(ref,target) for oid,ref,target in db.execute(
                'SELECT objective_id,project_reference,verified_assignment_target FROM workforce_objective_targets WHERE owner=? AND workspace=?',(owner,workspace))}
            deadlines=dict(db.execute('SELECT assignment_id,deadline FROM workforce_deadlines WHERE owner=? AND workspace=?',(owner,workspace)))
            limits=db.execute('SELECT max_active FROM workforce_limits WHERE owner=? AND workspace=?',(owner,workspace)).fetchone()
            contracts=dict(db.execute('SELECT assignment_id,max_cost FROM workforce_contracts WHERE owner=? AND workspace=?',(owner,workspace)))
            accepted=set()
            for aid,content,digest in db.execute("""SELECT a.id,v.content,v.sha256
                    FROM workforce_assignments a JOIN workforce_attempts t
                    ON (a.owner,a.workspace,a.id)=(t.owner,t.workspace,t.assignment_id)
                    JOIN workforce_versions v ON (t.owner,t.workspace,t.assignment_id,t.token)=
                                                 (v.owner,v.workspace,v.assignment_id,v.attempt)
                    JOIN workforce_reviews r ON (v.owner,v.workspace,v.assignment_id,v.attempt,v.version,v.sha256)=
                                                (r.owner,r.workspace,r.assignment_id,r.attempt,r.version,r.sha256)
                    WHERE a.owner=? AND a.workspace=? AND a.status='verified_complete' AND r.decision='accepted'""",
                    (owner,workspace)):
                if hashlib.sha256(content).hexdigest()==digest:
                    accepted.add(aid)
            alerts=db.execute("SELECT assignment_id,kind FROM workforce_alerts WHERE owner=? AND workspace=? AND state='open' ORDER BY assignment_id,kind",(owner,workspace)).fetchall()
            observations=db.execute('SELECT assignment_id,attempt,remote_id,evidence,cancellation,actual_cost FROM workforce_operations WHERE owner=? AND workspace=? ORDER BY rowid DESC LIMIT 100',(owner,workspace)).fetchall()
        stamp=time.time()
        capacity=limits[0] if limits else 1
        priority={oid:rank for oid,_,rank in objectives}
        active={}
        for item in assignments:
            if item['status'] in {'dispatching','in_progress','unknown','cancellation_requested'}:
                active.setdefault(item['agent_id'],[]).append(item)
        attention=[]
        for item in assignments:
            aid=item['id']
            state=item['status']
            if aid in accepted or state=='cancelled':
                continue
            def flag(kind,action,related=()):
                attention.append({'assignment_id':aid,'description':item['description'],'agent_id':item['agent_id'],
                                  'objective_id':item['objective_id'],'priority':priority.get(item['objective_id']),
                                  'kind':kind,'action':action,'related_assignments':list(related)})
            if state=='verified_complete':
                flag('evidence_unavailable','Inspect the accepted version and restore its integrity before using this result.')
                continue
            if aid in deadlines and deadlines[aid]<=stamp:
                flag('overdue','Review the assignment deadline and current evidence.')
            if state in {'unknown','cancellation_requested'}:
                flag('reconcile','Check the original remote operation before retrying or reassigning.')
            if state in {'awaiting_review','submitted_for_review'}:
                flag('review','Inspect the submitted version against the acceptance criteria.')
            if state!='assigned':
                continue
            waiting=[d for d in item['dependencies'] if d not in accepted]
            if waiting:
                flag('waiting_for_results','Review the prerequisite assignments.',waiting)
                continue
            occupied=active.get(item['agent_id'],[])
            if len(occupied)>=capacity:
                lower=[a['id'] for a in occupied if priority.get(a['objective_id'],0)>priority.get(item['objective_id'],5)]
                if lower:
                    flag('priority_conflict','Lower-priority work occupies this agent. Review it before changing its assignment.',lower)
                else:
                    flag('at_capacity','Wait for an active assignment or select another eligible agent.',[a['id'] for a in occupied])
            if policy and aid in contracts and contracts[aid]>policy[1]-policy[2]:
                flag('budget_shortfall','Review the cost limit or settle existing reservations.')
        counts={}
        performance={}
        for item in assignments:
            counts[item['status']]=counts.get(item['status'],0)+1
        with connect(self.path) as db:
            outcomes=db.execute('''SELECT o.producer,t.state FROM workforce_operations o JOIN
                (SELECT owner,workspace,assignment_id,token,state FROM workforce_attempts UNION ALL
                 SELECT owner,workspace,assignment_id,token,state FROM workforce_attempt_history) t
                ON (o.owner,o.workspace,o.assignment_id,o.attempt)=(t.owner,t.workspace,t.assignment_id,t.token) WHERE o.owner=? AND o.workspace=? AND o.producer IS NOT NULL''',(owner,workspace)).fetchall()
        for producer,state in outcomes:
            record=performance.setdefault(producer,{'attempted':0,'verified':0,'failed':0,'unknown':0})
            if state in {'verified_complete','failed','unknown','rejected','revision_requested'}:
                if state!='unknown':record['attempted']+=1
                record['verified' if state=='verified_complete' else 'unknown' if state=='unknown' else 'failed']+=1
        for record in performance.values():
            record['resolved']=record['verified']+record['failed']
            record['verified_success_rate']=record['verified']/record['resolved'] if record['resolved']>=5 else None
        objective_reports=[]
        for oid,description,rank in objectives:
            members=[a for a in assignments if a['objective_id']==oid]
            verified=sum(a['id'] in accepted for a in members)
            ref,target=targets.get(oid,(None,None))
            objective_reports.append({'id':oid,'description':description,'priority':rank,'assignments':len(members),
                                      'verified':verified,'project_reference':ref,'verified_assignment_target':target,
                                      'target_reached':None if target is None else verified>=target})
        recommendations=[]
        for aid,kind in alerts:
            action={'missed_deadline':'Review deadline and authorize cancellation or revised scope',
                    'status_stale':'Inspect the exact remote operation; activity beyond returned status is unknown',
                    'unknown':'Reconcile the exact attempt; never submit a replacement while effects are unresolved',
                    'awaiting_review':'Inspect the immutable artifact and record an exact owner review',
                    'budget_exceeded':'Reconcile receipts or change owner resource priorities; new dispatch is blocked'}.get(kind,'Inspect recorded evidence and approve the next safe action')
            recommendations.append({'assignment_id':aid,'risk':kind,'action':action})
        for objective in objectives:
            if not any(a['objective_id']==objective[0] for a in assignments):
                recommendations.append({'objective_id':objective[0],'risk':'unassigned_objective','action':'Plan eligible agents and create reviewed assignments'})
        for item in self.assignments.ready(owner,workspace):
            recommendations.append({'assignment_id':item['id'],'risk':'pending_execution',
                                    'action':'Inspect exact authorization and eligibility; a queued grant is not execution'})
        visibility=self.assignments.workforce.briefing(owner,workspace)
        for agent in visibility['decisions']:
            recommendations.append({'agent_id':agent['agent_id'],'risk':'connectivity_'+agent['reason'],
                                    'action':'Check the configured supported interface; connectivity does not establish task activity'})
        return {'attention':attention,'status_counts':counts,'actionable_recommendations':recommendations,
                'operation_observations':[{'assignment_id':r[0],'attempt':r[1],'remote_id':r[2],
                    'last_status':json.loads(r[3]).get('state') if r[3] else None,
                    'last_observed_at':json.loads(r[3]).get('observed_at') if r[3] else None,
                    'last_activity_event':json.loads(r[3]).get('activity_event') if r[3] else None,
                    'last_activity_at':json.loads(r[3]).get('activity_observed_at') if r[3] else None,
                    'cancellation':r[4],'agent_reported_cost_cents':r[5],
                    'activity':'Only documented status observations; internal tool activity may be unavailable'} for r in observations],
                'agent_visibility':visibility,
                'costs':[dict(zip(('assignment_id','attempt','reserved_cents','settled_cents'),r)) for r in costs],
                'interventions':[dict(zip(('assignment_id','attempt','kind','decision','decided'),r)) for r in decisions],
                'accomplished':[a['id'] for a in assignments if a['id'] in accepted],
                'working':[a['id'] for a in assignments if a['status'] in {'in_progress','dispatching'}],
                'owner_decisions':[{'assignment_id':a['id'],'state':a['status']} for a in assignments if a['status'] in {'blocked','unknown','failed','submitted_for_review','awaiting_review','rejected','revision_requested','cancellation_requested'}],
                'objectives':objective_reports,
                'performance':performance,
                'policy':dict(zip(('authority','budget_cents','committed_cents','stopped'),policy)) if policy else None,
                'evidence':[dict(zip(('assignment_id','attempt','state','started','deadline','artifact_sha256'),row)) for row in evidence],
                'limits':['Reservations are not measured external spend.','No deadline adherence or agent activity beyond configured observations is inferred.','Performance rates require at least five terminal observations and cover accepted owner reviews or exact-artifact checks only.']}


    def reopen_blocked(self, owner, workspace, assignment_id, attempt):
        """Trusted owner retries a proven non-dispatched attempt; history retained.

        Unknown, failed and active effects cannot use this operation. They need
        destination reconciliation, which this reference runtime does not offer.
        """
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("SELECT token,state,started,deadline FROM workforce_attempts WHERE owner=? AND workspace=? AND assignment_id=? AND token=? AND state='blocked'",(owner,workspace,assignment_id,attempt)).fetchone()
            if not row: raise ValueError('Exact non-dispatched blocked attempt required')
            db.execute('INSERT INTO workforce_attempt_history VALUES(?,?,?,?,?,?,?)',(owner,workspace,assignment_id,*row))
            db.execute('DELETE FROM workforce_attempts WHERE token=?',(attempt,))
            db.execute("UPDATE workforce_assignments SET status='assigned' WHERE owner=? AND workspace=? AND id=? AND status='blocked'",(owner,workspace,assignment_id))


    def deadline(self, owner, workspace, assignment_id, timestamp):
        if not isinstance(timestamp,(int,float)) or not math.isfinite(timestamp) or timestamp<=0:
            raise ValueError('Finite UTC epoch deadline required')
        with connect(self.path) as db:
            if not db.execute('SELECT 1 FROM workforce_assignments WHERE owner=? AND workspace=? AND id=?',(owner,workspace,assignment_id)).fetchone():
                raise ValueError('Owned assignment required')
            db.execute('INSERT INTO workforce_deadlines VALUES(?,?,?,?) ON CONFLICT(owner,workspace,assignment_id) DO UPDATE SET deadline=excluded.deadline',(owner,workspace,assignment_id,timestamp))

    def authorize_deadline_cancel(self, owner, workspace, assignment_id, attempt, deadline, adapter):
        """Preauthorize one cancel for this remote attempt at one exact UTC deadline."""
        self._remote_operation(owner,workspace,assignment_id,attempt,adapter)
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("""SELECT d.deadline,t.state FROM workforce_deadlines d JOIN workforce_attempts t
                USING(owner,workspace,assignment_id) WHERE d.owner=? AND d.workspace=? AND d.assignment_id=? AND t.token=?""",
                (owner,workspace,assignment_id,attempt)).fetchone()
            if not row or row[0]!=deadline or row[1] not in {'in_progress','unknown'}:
                raise ValueError('Current unresolved attempt and matching assignment deadline required')
            rule={'deadline':deadline,'binding':getattr(adapter,'binding',None)}
            existing=db.execute("""SELECT decision FROM workforce_interventions
                WHERE owner=? AND workspace=? AND assignment_id=? AND attempt=? AND kind='deadline_cancel_authorized'""",
                (owner,workspace,assignment_id,attempt)).fetchone()
            if existing and json.loads(existing[0])!=rule:
                raise ValueError('A different cancellation rule was already authorized for this attempt')
            self._decision(db,owner,workspace,assignment_id,attempt,'deadline_cancel_authorized',json.dumps(rule,sort_keys=True))
        return {'attempt':attempt,'deadline':deadline,'action':'request cancellation once'}

    def apply_deadline_cancellations(self, owner, workspace, adapters):
        """Never replay a possibly issued cancellation after a crash or disconnect."""
        with connect(self.path) as db:
            rows=db.execute("""SELECT i.assignment_id,i.attempt,i.decision,a.agent_id
                FROM workforce_interventions i JOIN workforce_assignments a
                ON (i.owner,i.workspace,i.assignment_id)=(a.owner,a.workspace,a.id)
                WHERE i.owner=? AND i.workspace=? AND i.kind='deadline_cancel_authorized'
                AND a.status IN ('unknown','in_progress')""",(owner,workspace)).fetchall()
        for aid,attempt,decision,agent in rows:
            rule=json.loads(decision)
            adapter=adapters.get(agent)
            if adapter is None or getattr(adapter,'binding',None)!=rule['binding']: continue
            with connect(self.path) as db:
                db.execute('BEGIN IMMEDIATE')
                ready=db.execute("""SELECT 1 FROM workforce_attempts t JOIN workforce_deadlines d
                    USING(owner,workspace,assignment_id) WHERE t.owner=? AND t.workspace=? AND t.assignment_id=?
                    AND t.token=? AND t.state IN ('unknown','in_progress') AND d.deadline=? AND d.deadline<=?""",
                    (owner,workspace,aid,attempt,rule['deadline'],time.time())).fetchone()
                if not ready: continue
                changed=db.execute("""INSERT OR IGNORE INTO workforce_interventions VALUES(?,?,?,?,
                    'deadline_cancel_claimed','Cancellation may have been issued; reconcile before further action',?)""",
                    (owner,workspace,aid,attempt,time.time())).rowcount
            if changed:
                try: outcome=self.cancel(owner,workspace,aid,attempt,adapter)
                except (ValueError,PermissionError,OSError): outcome={'cancellation':'unresolved'}
                with connect(self.path) as db:
                    self._decision(db,owner,workspace,aid,attempt,'deadline_cancel_outcome',outcome['cancellation'])

    def monitor(self, owner, workspace):
        """Coalesce deterministic risk records; never send unsolicited messages."""
        stamp=time.time()
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            rows=db.execute('SELECT a.id,a.status,d.deadline FROM workforce_assignments a LEFT JOIN workforce_deadlines d ON a.owner=d.owner AND a.workspace=d.workspace AND a.id=d.assignment_id WHERE a.owner=? AND a.workspace=?',(owner,workspace)).fetchall()
            for aid,status,deadline in rows:
                risks=set()
                if deadline is not None and deadline<stamp and status not in {'verified_complete','cancelled'}: risks.add('missed_deadline')
                if status in {'blocked','unknown','failed','submitted_for_review','awaiting_review','rejected','revision_requested','cancellation_requested'}: risks.add(status)
                if status in {'in_progress','unknown','cancellation_requested'}:
                    observation=db.execute('''SELECT t.started,o.evidence FROM workforce_attempts t LEFT JOIN workforce_operations o
                        ON t.token=o.attempt WHERE t.owner=? AND t.workspace=? AND t.assignment_id=?''',(owner,workspace,aid)).fetchone()
                    if observation:
                        seen=json.loads(observation[1]).get('observed_at',observation[0]) if observation[1] else observation[0]
                        if stamp-seen>60:risks.add('status_stale')
                expense=db.execute('''SELECT o.actual_cost,c.max_cost FROM workforce_operations o
                    JOIN workforce_attempts t ON t.token=o.attempt JOIN workforce_contracts c
                    ON (c.owner,c.workspace,c.assignment_id)=(o.owner,o.workspace,o.assignment_id)
                    WHERE (o.owner,o.workspace,o.assignment_id)=(?,?,?)''',(owner,workspace,aid)).fetchone()
                if expense and expense[0] is not None and expense[0]>expense[1]:risks.add('agent_reported_budget_overrun')
                db.execute("UPDATE workforce_alerts SET state='resolved',last_seen=? WHERE owner=? AND workspace=? AND assignment_id=? AND state='open'",(stamp,owner,workspace,aid))
                for risk in sorted(risks):
                    db.execute("INSERT INTO workforce_alerts VALUES(?,?,?,?,'open',?,?) ON CONFLICT(owner,workspace,assignment_id,kind) DO UPDATE SET state='open',last_seen=excluded.last_seen",(owner,workspace,aid,risk,stamp,stamp))
            policy=db.execute('SELECT committed,budget FROM workforce_policy WHERE owner=? AND workspace=?',(owner,workspace)).fetchone()
            db.execute("UPDATE workforce_alerts SET state='resolved',last_seen=? WHERE owner=? AND workspace=? AND assignment_id='' AND kind='budget_exceeded'",(stamp,owner,workspace))
            if policy and policy[0]>policy[1]:
                db.execute("INSERT INTO workforce_alerts VALUES(?,?,'','budget_exceeded','open',?,?) ON CONFLICT(owner,workspace,assignment_id,kind) DO UPDATE SET state='open',last_seen=excluded.last_seen",(owner,workspace,stamp,stamp))
            alerts=db.execute("SELECT assignment_id,kind,first_seen,last_seen FROM workforce_alerts WHERE owner=? AND workspace=? AND state='open' ORDER BY first_seen,assignment_id,kind",(owner,workspace)).fetchall()
        return [dict(zip(('assignment_id','kind','first_seen','last_seen'),row)) for row in alerts]

    def plan(self, owner, workspace, assignment_id=None, capabilities=None, preferred_role=None, expertise=None):
        """Explain eligible replacements before an exact owner-approved delegation."""
        item=next((a for a in self.assignments.list(owner,workspace) if a['id']==assignment_id),None)
        if assignment_id is not None and not item:raise ValueError('Owned assignment required')
        from supervision.store import CAPABILITIES
        if capabilities is not None and (not isinstance(capabilities,list) or any(c not in CAPABILITIES for c in capabilities)):
            raise ValueError('Supported capabilities required')
        if preferred_role is not None and (not isinstance(preferred_role,str) or not 1<=len(preferred_role.strip())<=200):
            raise ValueError('A bounded owner-defined role is required')
        from supervision.store import expertise_tags
        requested=set(expertise_tags([] if expertise is None else expertise))
        from collections import Counter
        queued=Counter(a['agent_id'] for a in self.assignments.list(owner,workspace)
                       if a['status']=='assigned' and a['id']!=assignment_id)
        report=self.report(owner,workspace); candidates=[]; excluded={}
        with connect(self.path) as db:
            for agent in self.assignments.workforce.agents(owner,workspace):
                eligibility=self._eligibility(db,owner,workspace,assignment_id,agent['id'])
                if not set(capabilities or [])<=set(agent['capabilities']):
                    eligibility['eligible']=False;eligibility['reasons'].append('Missing required execution capabilities')
                if not eligibility['eligible']:excluded[agent['id']]=eligibility['reasons'];continue
                stats=report['performance'].get(agent['id'],{})
                candidates.append({'agent_id':agent['id'],'name':agent['name'],'role':agent['role'],
                    'active_assignments':eligibility['active_assignments'],'queued_assignments':queued[agent['id']],
                    'expertise_matches':sorted(requested.intersection(agent['expertise'])),
                    'role_match':bool(preferred_role and preferred_role.strip().casefold()==agent['role'].strip().casefold()),
                    'verified_success_rate':stats.get('verified_success_rate'),'observations':stats.get('attempted',0),
                    'availability':agent['health'],'capabilities':agent['capabilities'],
                    'basis':'Configured execution capabilities and workload; outcomes are owner-reviewed; unknown expertise is not inferred'})
        candidates.sort(key=lambda a:(-len(a['expertise_matches']),not a['role_match'],a['active_assignments'],a['queued_assignments'],-(a['verified_success_rate'] or 0),a['agent_id']))
        return {'assignment_id':assignment_id,'candidates':candidates,'excluded':excluded,
                'recommendation':candidates[0] if candidates else None,'approval':'Selection never dispatches or authorizes reassignment'}

    def recommend_agent(self, owner, workspace, capability='submit', min_samples=5):
        """Bounded recommendation from this owner's observed exact-artifact tasks.

        No fabricated rating for insufficient samples; transport capability is
        owner-declared, not inferred domain expertise. No automatic reassignment.
        """
        if type(min_samples) is not int or min_samples<5: raise ValueError('At least five observations required')
        report=self.report(owner,workspace); assignments=self.assignments.list(owner,workspace)
        with connect(self.path) as db:
            row=db.execute('SELECT max_active FROM workforce_limits WHERE owner=? AND workspace=?',(owner,workspace)).fetchone()
        limit=row[0] if row else 1
        candidates=[]
        for agent in self.assignments.workforce.agents(owner,workspace):
            stats=report['performance'].get(agent['id'])
            if not agent['enabled'] or capability not in agent['capabilities'] or not stats or stats['resolved']<min_samples:
                continue
            workload=sum(a['agent_id']==agent['id'] and a['status'] in {'dispatching','in_progress','unknown','cancellation_requested'} for a in assignments)
            if workload>=limit or agent['health']=='unavailable':
                continue
            rate=stats['verified']/stats['resolved']; n=stats['resolved']; z=1.96
            center=(rate+z*z/(2*n))/(1+z*z/n)
            margin=z*math.sqrt(rate*(1-rate)/n+z*z/(4*n*n))/(1+z*z/n)
            candidates.append({'success_rate_interval_95':[max(0,center-margin),min(1,center+margin)],'agent_id':agent['id'],'verified_success_rate':rate,
                               'observations':n,'unresolved_observations':stats['unknown'],'active_assignments':workload,
                               'uncertainty':'Observed sample rate; task mix may differ and future quality is not guaranteed.'})
        candidates.sort(key=lambda a:(-a['verified_success_rate'],a['active_assignments'],a['agent_id']))
        recommended=candidates[0] if candidates and candidates[0]['verified_success_rate']>0 else None
        return {'recommendation':recommended,'candidates':candidates,
                'basis':'Owner-declared transport capability and historical exact-artifact outcomes; not a general model ranking.',
                'limitation':None if recommended else 'Insufficient eligible successful evidence; owner selection required.'}
