"""Persistent owner-defined objectives and dependency-gated assignments.

This ledger does not submit external work. Dispatch adapters must use existing
approval/permission enforcement before any external side effect.
"""
import json
import uuid
from supervision.store import WorkforceStore
from supervision.database import connect

class AssignmentStore:
    def __init__(self, workforce: WorkforceStore):
        self.workforce = workforce
        self.path = workforce.path
        with connect(self.path) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_objectives(
                owner TEXT NOT NULL,workspace TEXT NOT NULL,id TEXT NOT NULL,
                description TEXT NOT NULL,priority INTEGER NOT NULL,
                PRIMARY KEY(owner,workspace,id))''')
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_assignments(
                owner TEXT NOT NULL,workspace TEXT NOT NULL,id TEXT NOT NULL,
                objective_id TEXT NOT NULL,agent_id TEXT NOT NULL,description TEXT NOT NULL,
                criteria TEXT NOT NULL,dependencies TEXT NOT NULL,status TEXT NOT NULL,
                submission TEXT, PRIMARY KEY(owner,workspace,id))''')

    def objective(self, owner, workspace, description, priority=3):
        self.workforce._scope(owner, workspace)
        if not isinstance(description,str) or not 1 <= len(description) <= 2000 or type(priority) is not int or not 1 <= priority <= 5:
            raise ValueError('Bounded objective and priority 1–5 required')
        oid=uuid.uuid4().hex
        with connect(self.path) as db:
            db.execute('INSERT INTO workforce_objectives VALUES(?,?,?,?,?)',(owner,workspace,oid,description,priority))
        return oid

    def assign(self, owner, workspace, objective_id, agent_id, description, criteria, dependencies=()):
        self.workforce._scope(owner,workspace)
        if not isinstance(description,str) or not 1 <= len(description) <= 4000:
            raise ValueError('Bounded assignment description required')
        if not isinstance(criteria,list) or not 1 <= len(criteria) <= 20 or any(not isinstance(c,str) or not 1 <= len(c) <= 1000 for c in criteria):
            raise ValueError('Explicit acceptance criteria required')
        if not isinstance(dependencies,(list,tuple)) or len(dependencies)>50 or any(not isinstance(d,str) for d in dependencies):
            raise ValueError('Bounded dependency identities required')
        aid=uuid.uuid4().hex
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM workforce_objectives WHERE owner=? AND workspace=? AND id=?',(owner,workspace,objective_id)).fetchone():
                raise ValueError('Objective unavailable')
            agent=db.execute('SELECT enabled,capabilities FROM workforce_agents WHERE owner=? AND workspace=? AND id=?',(owner,workspace,agent_id)).fetchone()
            if not agent or not agent[0] or 'submit' not in json.loads(agent[1]):
                raise ValueError('Enabled submission-capable agent required')
            for dependency in dependencies:
                if not db.execute('SELECT 1 FROM workforce_assignments WHERE owner=? AND workspace=? AND id=? AND objective_id=?',(owner,workspace,dependency,objective_id)).fetchone():
                    raise ValueError('Dependencies must exist in the same objective')
            # Dependencies only reference already-existing immutable edges: cycles cannot be introduced.
            db.execute('INSERT INTO workforce_assignments VALUES(?,?,?,?,?,?,?,?,?,?)',
                       (owner,workspace,aid,objective_id,agent_id,description,json.dumps(criteria),json.dumps(sorted(set(dependencies))),'assigned',None))
        return aid

    def list(self, owner, workspace):
        self.workforce._scope(owner,workspace)
        with connect(self.path) as db:
            rows=db.execute('SELECT id,objective_id,agent_id,description,criteria,dependencies,status,submission FROM workforce_assignments a WHERE owner=? AND workspace=? ORDER BY (SELECT priority FROM workforce_objectives o WHERE o.owner=a.owner AND o.workspace=a.workspace AND o.id=a.objective_id),a.rowid',(owner,workspace)).fetchall()
        result=[]
        for row in rows:
            item=dict(zip(('id','objective_id','agent_id','description','criteria','dependencies','status','submission'),row))
            for key in ('criteria','dependencies'): item[key]=json.loads(item[key])
            result.append(item)
        return result

    def ready(self, owner, workspace):
        assignments=self.list(owner,workspace); by_id={a['id']:a for a in assignments}
        return [a for a in assignments if a['status']=='assigned' and all(by_id[d]['status']=='verified_complete' for d in a['dependencies'])]

    def submit(self, owner, workspace, assignment_id, agent_id, artifact_reference):
        """Trusted adapter binds agent identity; reported completion is only review."""
        self.workforce._scope(owner,workspace)
        if not isinstance(artifact_reference,str) or not 1 <= len(artifact_reference) <= 1000:
            raise ValueError('Bounded artifact reference required')
        with connect(self.path) as db:
            changed=db.execute("UPDATE workforce_assignments SET status='submitted_for_review',submission=? WHERE owner=? AND workspace=? AND id=? AND agent_id=? AND status='assigned'",
                               (artifact_reference,owner,workspace,assignment_id,agent_id)).rowcount
            if not changed: raise ValueError('Assignment unavailable or already submitted')
        # Deliberately no public method accepting an agent's verified=true flag.
