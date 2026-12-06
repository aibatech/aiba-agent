"""Deterministic owner-policy coordination, with explainable blocking."""
import json
import time
from supervision.database import connect


class Coordination:
    from pathlib import Path
    from supervision.assignments import AssignmentStore
    path: Path
    assignments: AssignmentStore
    def _init_coordination(self, db):
        db.execute('''CREATE TABLE IF NOT EXISTS workforce_limits(
            owner TEXT NOT NULL,workspace TEXT NOT NULL,max_active INTEGER NOT NULL,
            PRIMARY KEY(owner,workspace))''')
        db.execute('''CREATE TABLE IF NOT EXISTS workforce_requirements(
            owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
            capabilities TEXT NOT NULL,PRIMARY KEY(owner,workspace,assignment_id))''')
        db.execute('''CREATE TABLE IF NOT EXISTS workforce_interventions(
            owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
            attempt TEXT NOT NULL,kind TEXT NOT NULL,decision TEXT NOT NULL,decided REAL NOT NULL,
            PRIMARY KEY(owner,workspace,assignment_id,attempt,kind))''')
        db.execute('''CREATE TABLE IF NOT EXISTS workforce_costs(
            owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
            attempt TEXT NOT NULL,reserved INTEGER NOT NULL,settled INTEGER,
            evidence TEXT,PRIMARY KEY(owner,workspace,assignment_id,attempt))''')

    def workload_limit(self, owner, workspace, max_active=1):
        self.assignments.workforce._scope(owner,workspace)
        if type(max_active) is not int or not 1<=max_active<=100: raise ValueError('Workload limit must be 1–100')
        with connect(self.path) as db:
            db.execute('INSERT INTO workforce_limits VALUES(?,?,?) ON CONFLICT(owner,workspace) DO UPDATE SET max_active=excluded.max_active',(owner,workspace,max_active))

    def require_capabilities(self, owner, workspace, aid, capabilities):
        from supervision.store import CAPABILITIES
        if not isinstance(capabilities,list) or any(c not in CAPABILITIES for c in capabilities): raise ValueError('Declared capabilities required')
        with connect(self.path) as db:
            if not db.execute("SELECT 1 FROM workforce_assignments WHERE owner=? AND workspace=? AND id=? AND status='assigned'",(owner,workspace,aid)).fetchone(): raise ValueError('Unstarted owned assignment required')
            if db.execute('SELECT 1 FROM workforce_contracts WHERE owner=? AND workspace=? AND assignment_id=?',(owner,workspace,aid)).fetchone(): raise ValueError('Set requirements before the reviewed contract')
            db.execute('INSERT INTO workforce_requirements VALUES(?,?,?,?) ON CONFLICT(owner,workspace,assignment_id) DO UPDATE SET capabilities=excluded.capabilities',(owner,workspace,aid,json.dumps(sorted(set(capabilities)))))

    def _eligibility(self, db, owner, workspace, aid, agent_id):
        reasons=[]
        agent=db.execute('SELECT enabled,capabilities,health FROM workforce_agents WHERE owner=? AND workspace=? AND id=?',(owner,workspace,agent_id)).fetchone()
        requirements=db.execute('SELECT capabilities FROM workforce_requirements WHERE owner=? AND workspace=? AND assignment_id=?',(owner,workspace,aid)).fetchone()
        required=set(json.loads(requirements[0])) if requirements else {'submit'}
        required.add('submit')
        if not agent or not agent[0]: reasons.append('Agent missing or disabled')
        elif not required<=set(json.loads(agent[1])): reasons.append('Agent lacks required declared capabilities')
        elif agent[2]=='unavailable':reasons.append('Last independent connectivity check failed')
        limit=db.execute('SELECT max_active FROM workforce_limits WHERE owner=? AND workspace=?',(owner,workspace)).fetchone()
        active=db.execute("SELECT COUNT(*) FROM workforce_assignments WHERE owner=? AND workspace=? AND agent_id=? AND status IN ('dispatching','in_progress','unknown','cancellation_requested')",(owner,workspace,agent_id)).fetchone()[0]
        if active>=(limit[0] if limit else 1): reasons.append('Agent workload limit reached; unresolved work counts as active')
        deadline=db.execute('SELECT deadline FROM workforce_deadlines WHERE owner=? AND workspace=? AND assignment_id=?',(owner,workspace,aid)).fetchone()
        if deadline and deadline[0]<=time.time(): reasons.append('Assignment deadline expired; owner intervention required')
        return {'eligible':not reasons,'reasons':reasons,'required_capabilities':sorted(required),'active_assignments':active,'max_active':limit[0] if limit else 1}

    def eligibility(self, owner, workspace, aid):
        item=next((a for a in self.assignments.list(owner,workspace) if a['id']==aid),None)
        if not item: raise ValueError('Owned assignment required')
        with connect(self.path) as db:
            result=self._eligibility(db,owner,workspace,aid,item['agent_id'])
            policy=db.execute('SELECT authority,budget,committed,stopped FROM workforce_policy WHERE owner=? AND workspace=?',(owner,workspace)).fetchone()
            contract=db.execute('SELECT max_cost FROM workforce_contracts WHERE owner=? AND workspace=? AND assignment_id=?',(owner,workspace,aid)).fetchone()
        if item['status']!='assigned':result['reasons'].append('Assignment already attempted; inspect its exact recovery state')
        if not policy or policy[0]<3 or policy[3]:result['reasons'].append('Coordination authority required and emergency stop must be clear')
        if not contract:result['reasons'].append('Reviewed operation contract required')
        elif policy and policy[2]+contract[0]>policy[1]:result['reasons'].append('Insufficient owner budget for the reservation')
        statuses={a['id']:a['status'] for a in self.assignments.list(owner,workspace)}
        if any(statuses.get(dep)!='verified_complete' for dep in item['dependencies']):result['reasons'].append('Dependency not independently verified')
        result['eligible']=not result['reasons']
        return result

    def reassign(self, owner, workspace, assignment_id, attempt, replacement, reason):
        """Replace a producer only after non-dispatch or an explicit terminal review."""
        if not isinstance(reason,str) or not 1<=len(reason.strip())<=2000:
            raise ValueError('A bounded intervention reason is required')
        identity=(owner,workspace,assignment_id)
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            current=db.execute("""SELECT t.token,t.state,t.started,t.deadline,a.agent_id
                FROM workforce_attempts t JOIN workforce_assignments a
                ON (a.owner,a.workspace,a.id)=(t.owner,t.workspace,t.assignment_id)
                WHERE (a.owner,a.workspace,a.id)=(?,?,?) AND t.token=? AND t.state=a.status""",
                (*identity,attempt)).fetchone()
            classification=db.execute('SELECT operation_class FROM workforce_contracts WHERE (owner,workspace,assignment_id)=(?,?,?)',identity).fetchone()
            retryable_failure=current and current[1]=='failed' and classification and classification[0]=='artifact_only'
            if not current or (current[1] not in {'blocked','rejected','revision_requested','cancelled'} and not retryable_failure):
                raise ValueError('Exact safely terminated or undispatched attempt required')
            if current[4]==replacement:
                raise ValueError('A different agent is required')
            eligibility=self._eligibility(db,owner,workspace,assignment_id,replacement)
            if not eligibility['eligible']:
                raise ValueError('; '.join(eligibility['reasons']))
            db.execute('INSERT INTO workforce_attempt_history VALUES(?,?,?,?,?,?,?)',(*identity,*current[:4]))
            db.execute('DELETE FROM workforce_attempts WHERE token=?',(attempt,))
            # A new producer needs a newly reviewed destination and dispatch grant.
            db.execute('DELETE FROM workforce_contracts WHERE (owner,workspace,assignment_id)=(?,?,?)',identity)
            db.execute("UPDATE workforce_assignments SET agent_id=?,status='assigned',submission=NULL WHERE (owner,workspace,id)=(?,?,?)",(replacement,*identity))
            self._decision(db,*identity,attempt,'reassign',json.dumps({'from':current[4],'to':replacement,'reason':reason}))
        return {'status':'assigned','agent_id':replacement,'next':'Review a new contract and authorize dispatch'}

    def retry(self, owner, workspace, assignment_id, attempt):
        """Owner-approved artifact-only terminal retry. Unknown effects never qualify."""
        identity=(owner,workspace,assignment_id)
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('''SELECT t.token,t.state,t.started,t.deadline FROM workforce_attempts t
                JOIN workforce_contracts c ON (c.owner,c.workspace,c.assignment_id)=(t.owner,t.workspace,t.assignment_id)
                WHERE (t.owner,t.workspace,t.assignment_id)=(?,?,?) AND t.token=? AND t.state='failed'
                AND c.operation_class='artifact_only' ''',(*identity,attempt)).fetchone()
            if not row:raise ValueError('Exact terminal failure under an owner-reviewed artifact-only contract required')
            db.execute('INSERT INTO workforce_attempt_history VALUES(?,?,?,?,?,?,?)',(*identity,*row))
            db.execute('DELETE FROM workforce_attempts WHERE token=?',(attempt,))
            db.execute("UPDATE workforce_assignments SET status='assigned' WHERE (owner,workspace,id)=(?,?,?)",identity)
            self._decision(db,*identity,attempt,'retry','Terminal artifact-only failure; new exact dispatch approval required')
        return {'status':'assigned','approval':'Fresh exact dispatch approval required; prior cost reservation retained'}

    def settle_cost(self, owner, workspace, aid, attempt, actual_cents, evidence):
        """Explicit owner settlement from a receipt; unknown reservations stay held.

        Worker-reported amounts remain advisory. Settlement never raises limits.
        """
        if type(actual_cents) is not int or not 0<=actual_cents<=10**9 or not isinstance(evidence,str) or not 1<=len(evidence)<=2000:
            raise ValueError('Bounded cost and owner-reviewed receipt required')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('''SELECT c.reserved,c.settled,t.state FROM workforce_costs c
                JOIN (SELECT token,state FROM workforce_attempts UNION ALL SELECT token,state FROM workforce_attempt_history) t ON c.attempt=t.token WHERE c.owner=? AND c.workspace=? AND c.assignment_id=? AND c.attempt=?''',(owner,workspace,aid,attempt)).fetchone()
            if not row or row[1] is not None or row[2] not in {'verified_complete','awaiting_review','rejected','revision_requested','failed','cancelled'}: raise ValueError('Unsettled terminal operation receipt required')
            db.execute('UPDATE workforce_costs SET settled=?,evidence=? WHERE attempt=?',(actual_cents,evidence,attempt))
            db.execute('UPDATE workforce_policy SET committed=committed+? WHERE owner=? AND workspace=?',(actual_cents-row[0],owner,workspace))
        return {'settled_cents':actual_cents,'attempt':attempt}

    def _decision(self, db, owner, workspace, aid, attempt, kind, decision):
        db.execute('INSERT OR IGNORE INTO workforce_interventions VALUES(?,?,?,?,?,?,?)',(owner,workspace,aid,attempt,kind,decision,time.time()))
