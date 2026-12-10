from __future__ import annotations
import json,sqlite3,uuid
from datetime import datetime,timezone
from pathlib import Path
from sqlite_utils import connect
def now():return datetime.now(timezone.utc).isoformat()
class TaskStore:
    def __init__(self,path:Path):self.path=path;self._init()
    def _init(self):
        with connect(self.path) as c:
            c.execute('CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,input TEXT NOT NULL,status TEXT NOT NULL,steps INTEGER NOT NULL DEFAULT 0,result TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,events TEXT NOT NULL DEFAULT "[]",checkpoint TEXT)')
            cols={row[1] for row in c.execute('PRAGMA table_info(tasks)')}
            if 'owner' not in cols:c.execute('ALTER TABLE tasks ADD COLUMN owner TEXT')
            if 'execution_token' not in cols:c.execute('ALTER TABLE tasks ADD COLUMN execution_token TEXT')
            c.execute("UPDATE tasks SET execution_token=lower(hex(randomblob(16))) WHERE execution_token IS NULL")
            c.execute('''CREATE TABLE IF NOT EXISTS task_actions(
                task_id TEXT NOT NULL, fingerprint TEXT NOT NULL, tool TEXT NOT NULL,
                status TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY(task_id,fingerprint))''')
            if 'attempt' not in {r[1] for r in c.execute('PRAGMA table_info(task_actions)')}:
                c.execute('ALTER TABLE task_actions ADD COLUMN attempt TEXT')
            c.execute("UPDATE task_actions SET attempt=lower(hex(randomblob(16))) WHERE attempt IS NULL")
            if 'outcome' not in {r[1] for r in c.execute('PRAGMA table_info(task_actions)')}:
                c.execute("ALTER TABLE task_actions ADD COLUMN outcome TEXT NOT NULL DEFAULT 'unknown'")
                c.execute("UPDATE task_actions SET outcome=CASE status WHEN 'verified' THEN 'verified_success' WHEN 'running' THEN 'attempted' ELSE 'unknown' END")
            if 'receipt' not in {r[1] for r in c.execute('PRAGMA table_info(task_actions)')}:
                c.execute('ALTER TABLE task_actions ADD COLUMN receipt TEXT')
            c.execute('''CREATE TABLE IF NOT EXISTS task_feedback(
                task_id TEXT PRIMARY KEY, owner TEXT NOT NULL, workflow_id TEXT NOT NULL,
                accepted INTEGER NOT NULL, note TEXT NOT NULL, updated_at TEXT NOT NULL)''')

    def feedback(self, task_id, owner, workflow_id, accepted, note=''):
        """Trusted operator input; never registered as a model-callable tool."""
        import re
        if not isinstance(owner,str) or not owner.strip() or owner=='shared':raise ValueError('Exact owner required')
        if not isinstance(workflow_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',workflow_id):raise ValueError('Explicit workflow identity required')
        if type(accepted) is not bool or not isinstance(note,str) or len(note)>5000:raise ValueError('Invalid feedback')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            task=db.execute('SELECT owner,status,events FROM tasks WHERE id=?',(task_id,)).fetchone()
            if not task or task[0]!=owner:raise ValueError('Task unavailable to this owner')
            if task[1]=='running' or (accepted and task[1]!='complete'):raise ValueError('Feedback must reflect a terminal task outcome')
            db.execute('INSERT OR REPLACE INTO task_feedback VALUES(?,?,?,?,?,?)',
                       (task_id,owner,workflow_id,int(accepted),note,now()))
        return {'task_id':task_id,'workflow_id':workflow_id,'accepted':accepted}

    def learning_context(self,owner,query,limit=3,char_budget=3000):
        """Read current owner feedback, never infer executable arguments or grants.

        Only an explicitly named owner workflow matches. Generic tool overlap is
        insufficient: project-note must not teach a shopping-note request.
        """
        import re
        from reasoning.verification import completion_evidence
        from tools.base import ToolResult
        if not isinstance(owner,str) or not owner or owner=='shared' or limit<=0 or char_budget<=0:return []
        normalized=' '.join(re.findall(r'[a-z0-9]+',str(query)[:8000].casefold()))
        with connect(self.path) as db:
            db.row_factory=sqlite3.Row
            rows=db.execute('''SELECT t.id,t.status,t.events,f.workflow_id,f.accepted,f.note,f.updated_at AS feedback_at
                FROM task_feedback f JOIN tasks t ON t.id=f.task_id AND t.owner=f.owner
                WHERE f.owner=? ORDER BY f.updated_at DESC,t.id DESC LIMIT 200''',(owner,)).fetchall()
        groups={}
        for row in rows:
            workflow=row['workflow_id'];phrase=' '.join(re.findall(r'[a-z0-9]+',workflow.casefold()))
            if not phrase or (' '+phrase+' ') not in (' '+normalized+' '):continue
            group=groups.setdefault(workflow,{'workflow_id':workflow,'verified_successes':0,'owner_rejections':0,'observed_failures':0,'unknown_outcomes':0,'latest_owner_note':'','evidence_task_ids':[],'recent_decisions':[]})
            if row['note'] and not group['latest_owner_note']:
                group['latest_owner_note']=row['note'][:500]
            results=[e['tool_result'] for e in json.loads(row['events']) if 'tool_result' in e]
            actions=self.actions(row['id'])
            verified=bool(results) and all(completion_evidence(r.get('tool'),ToolResult(r.get('ok',False),verified=r.get('verified'))) for r in results) and all(a['status']=='verified' for a in actions)
            decision=None
            if not row['accepted']:group['owner_rejections']+=1
            elif row['status']=='complete' and verified:
                group['verified_successes']+=1
                sequence=[r['tool'] for r in results if isinstance(r.get('tool'),str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,80}',r['tool'])]
                decision=sequence
            group['recent_decisions'].append(decision)
            if any(a.get('outcome')=='unknown' or a['status']=='running' for a in actions):group['unknown_outcomes']+=1
            elif any(r.get('outcome')=='failed' or (not r.get('ok') and r.get('verified') is False) for r in results):group['observed_failures']+=1
            group['evidence_task_ids'].append(row['id'])
        selected=[]
        for group in groups.values():
            sequences=group.pop('recent_decisions')[:3]
            # Three fresh accepted results can supersede an older failed path.
            # A later correction or unresolved effect immediately fences advice.
            group['preferred_tool_sequence']=sequences[0] if len(sequences)==3 and sequences[0] and all(s==sequences[0] for s in sequences) and not group['unknown_outcomes'] else []
            group['evidence_task_ids']=group['evidence_task_ids'][:10]
            group['authority']='Advisory evidence only; current requirements, permissions and independent verification still apply'
            if len(json.dumps(selected+[group]))>char_budget:continue
            selected.append(group)
            if len(selected)>=min(limit,5):break
        return selected
    def create(self,text,owner=None):
        i=str(uuid.uuid4());t=now()
        with connect(self.path) as c:c.execute('INSERT INTO tasks(id,input,status,created_at,updated_at,owner,execution_token) VALUES(?,?,?,?,?,?,?)',(i,text,'running',t,t,owner,uuid.uuid4().hex))
        return i
    def operation_task(self,owner,operation_id):
        """Stable connector operation identity; no payload/secret in the record."""
        import hashlib
        if not owner or not isinstance(operation_id,str) or not 1<=len(operation_id)<=500:raise ValueError('Bounded owner operation required')
        i='delivery-'+hashlib.sha256(json.dumps([owner,operation_id]).encode()).hexdigest();t=now()
        with connect(self.path) as db:
            db.execute('INSERT OR IGNORE INTO tasks(id,input,status,created_at,updated_at,owner,execution_token) VALUES(?,?,?,?,?,?,?)',
                       (i,'Connector operation','running',t,t,owner,uuid.uuid4().hex))
        return i
    def event(self,i,event):
        with connect(self.path) as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT events,steps FROM tasks WHERE id=?',(i,)).fetchone();events=json.loads(row[0]);events.append(event)
            c.execute('UPDATE tasks SET events=?,steps=?,checkpoint=?,updated_at=? WHERE id=?',(json.dumps(events),row[1]+1,json.dumps(event),now(),i))
    def execution_token(self, task_id):
        task = self.get(task_id)
        if task is None or not task.get('execution_token'):
            raise ValueError('Task execution identity unavailable')
        return task['execution_token']
    def finish(self,i,result,status='complete',execution_token=None):
        with connect(self.path) as c:
            if execution_token is None:return c.execute('UPDATE tasks SET status=?,result=?,updated_at=? WHERE id=?',(status,result,now(),i)).rowcount==1
            return c.execute('UPDATE tasks SET status=?,result=?,updated_at=? WHERE id=? AND execution_token=?',(status,result,now(),i,execution_token)).rowcount==1
    def recover_interrupted(self):
        with connect(self.path) as c:
            rows=c.execute("SELECT id,input FROM tasks WHERE status='running'").fetchall()
            c.execute("UPDATE task_actions SET outcome='unknown' WHERE status='running' AND task_id IN (SELECT id FROM tasks WHERE status='running')")
            c.execute("UPDATE tasks SET status='interrupted',updated_at=? WHERE status='running'",(now(),));return rows
    def get(self,i):
        with connect(self.path) as c:
            c.row_factory=sqlite3.Row;r=c.execute('SELECT * FROM tasks WHERE id=?',(i,)).fetchone();return dict(r) if r else None

    def actions(self,task_id):
        with connect(self.path) as db:
            db.row_factory=sqlite3.Row
            return [dict(r) for r in db.execute('SELECT * FROM task_actions WHERE task_id=? ORDER BY fingerprint',(task_id,))]

    def action_start(self,task_id,name,fingerprint,execution_token=None):
        """Commit before dispatch; unknown effects require an operator decision."""
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            task=db.execute('SELECT execution_token FROM tasks WHERE id=?',(task_id,)).fetchone()
            if not task:raise ValueError('Unknown task')
            if execution_token is not None and task[0]!=execution_token:
                from runtime.control import ExecutionStopped
                raise ExecutionStopped('Task ownership changed before dispatch')
            row=db.execute('SELECT status FROM task_actions WHERE task_id=? AND fingerprint=?',(task_id,fingerprint)).fetchone()
            if row and row[0]!='retryable':raise ValueError('Action already attempted; reconcile uncertain effects before replay')
            attempt=uuid.uuid4().hex
            db.execute('INSERT OR REPLACE INTO task_actions(task_id,fingerprint,tool,status,updated_at,attempt,outcome) VALUES(?,?,?,?,?,?,?)',(task_id,fingerprint,name,'running',now(),attempt,'attempted'))
        return attempt

    def action_result(self,task_id,fingerprint,result,verified,attempt):
        status='verified' if verified else ('retryable' if result.dispatched is False else 'unknown')
        with connect(self.path) as db:
            changed=db.execute("UPDATE task_actions SET status=?,outcome=?,updated_at=? WHERE task_id=? AND fingerprint=? AND attempt=? AND status='running'",
                       (status,'verified_success' if verified else result.outcome,now(),task_id,fingerprint,attempt)).rowcount
            if not changed:
                observed=db.execute("SELECT status FROM task_actions WHERE task_id=? AND fingerprint=? AND attempt=? AND receipt IS NOT NULL",(task_id,fingerprint,attempt)).fetchone()
                if observed and observed[0]=='verified':return  # Signed delivery raced the send response.
                from runtime.control import ExecutionStopped
                raise ExecutionStopped('Stale action result rejected; inspect current task state')
            row=db.execute('SELECT tool FROM task_actions WHERE task_id=? AND fingerprint=?',(task_id,fingerprint)).fetchone()
            if row and row[0]=='connector_send':
                db.execute('UPDATE tasks SET status=?,result=?,updated_at=? WHERE id=?',('complete' if verified else 'partial','verified_success' if verified else result.outcome,now(),task_id))

    def bind_delivery_receipt(self,task_id,fingerprint,attempt,receipt):
        if not isinstance(receipt,str) or not 1<=len(receipt)<=300:raise ValueError('Bounded message receipt required')
        with connect(self.path) as db:
            changed=db.execute("UPDATE task_actions SET receipt=? WHERE task_id=? AND fingerprint=? AND attempt=? AND status='running' AND tool='connector_send'",
                               (receipt,task_id,fingerprint,attempt)).rowcount
            if not changed:raise ValueError('Exact current delivery required')

    def observe_delivery(self,owner,receipt,delivered):
        """Trusted signed-webhook ingress only, never a model-callable action."""
        if type(delivered) is not bool:raise ValueError('Terminal delivery observation required')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            rows=db.execute("SELECT a.task_id,a.fingerprint,a.attempt,a.outcome FROM task_actions a JOIN tasks t ON t.id=a.task_id WHERE t.owner=? AND a.receipt=? AND a.tool='connector_send'",(owner,receipt)).fetchall()
            if len(rows)!=1:return False
            task,fp,attempt,outcome=rows[0]
            # Reordered failure notifications cannot undo a delivered record.
            if outcome=='verified_success':return delivered
            db.execute("UPDATE task_actions SET status=?,outcome=?,updated_at=? WHERE task_id=? AND fingerprint=? AND attempt=?",
                       ('verified' if delivered else 'unknown','verified_success' if delivered else 'failed',now(),task,fp,attempt))
            db.execute('UPDATE tasks SET status=?,result=?,updated_at=? WHERE id=?',('complete' if delivered else 'partial','Verified delivery' if delivered else 'Delivery failed',now(),task))
        return True

    def reconcile_action(self,task_id,owner,fingerprint,resolution,attempt):
        if resolution not in {'verified','retry'}:raise ValueError('Invalid resolution')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            task=db.execute('SELECT owner,status,events FROM tasks WHERE id=?',(task_id,)).fetchone()
            if not owner or not task or task[0]!=owner or task[1]=='running':raise ValueError('Stopped task belonging to this owner required')
            changed=db.execute("UPDATE task_actions SET status=?,outcome=?,updated_at=? WHERE task_id=? AND fingerprint=? AND attempt=? AND status IN ('running','unknown')",
                               ('verified' if resolution=='verified' else 'retryable','verified_success' if resolution=='verified' else 'unknown',now(),task_id,fingerprint,attempt)).rowcount
            if not changed:raise ValueError('Exact unresolved action required')
            events=json.loads(task[2]);events.append({'action_reconciliation':{'fingerprint':fingerprint,'attempt':attempt,'resolution':resolution,'at':now()}})
            db.execute('UPDATE tasks SET events=?,updated_at=? WHERE id=?',(json.dumps(events),now(),task_id))
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='task_plans'").fetchone():
                row=db.execute('SELECT steps FROM task_plans WHERE task_id=?',(task_id,)).fetchone()
                if row:
                    steps=json.loads(row[0])
                    for step in steps:
                        if step.get('fingerprint')==fingerprint:
                            step['status']='verified' if resolution=='verified' else 'pending'
                            step['reconciliation']={'owner':owner,'fingerprint':fingerprint,'resolution':resolution,'at':now()}
                    db.execute('UPDATE task_plans SET steps=? WHERE task_id=?',(json.dumps(steps),task_id))
        return self.actions(task_id)

    def set_plan(self, task_id, steps):
        if not isinstance(steps,list) or not 1<=len(steps)<=20 or any(not isinstance(s,str) or not s.strip() or len(s)>500 for s in steps):
            raise ValueError('Plan requires 1-20 short, nonempty steps')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT checkpoint FROM tasks WHERE id=?',(task_id,)).fetchone()
            if row is None:raise KeyError(task_id)
            db.execute('CREATE TABLE IF NOT EXISTS task_plans(task_id TEXT PRIMARY KEY, steps TEXT NOT NULL)')
            if db.execute('SELECT 1 FROM task_plans WHERE task_id=?',(task_id,)).fetchone():
                raise ValueError('An active plan cannot be silently replaced')
            db.execute('INSERT INTO task_plans VALUES (?,?)',(task_id,json.dumps([{'description':s,'status':'pending'} for s in steps])))
        return self.plan(task_id)

    def plan(self, task_id):
        with connect(self.path) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='task_plans'").fetchone():return []
            row=db.execute('SELECT steps FROM task_plans WHERE task_id=?',(task_id,)).fetchone()
            return json.loads(row[0]) if row else []

    def plan_result(self, task_id, index, ok, verified=None):
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT steps FROM task_plans WHERE task_id=?',(task_id,)).fetchone()
            if not row:raise ValueError('No active plan')
            steps=json.loads(row[0])
            if type(index) is not int or not 0<=index<len(steps):raise ValueError('Invalid plan step')
            steps[index]['status']='verified' if ok and verified is True else ('unknown' if ok and verified is False else ('executed' if ok else 'blocked'))
            db.execute('UPDATE task_plans SET steps=? WHERE task_id=?',(json.dumps(steps),task_id))
        return steps

    def plan_start(self, task_id, index, fingerprint):
        """Durably fence a step before dispatch; interrupted effects are never replayed."""
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT steps FROM task_plans WHERE task_id=?',(task_id,)).fetchone()
            if not row:raise ValueError('No active plan')
            steps=json.loads(row[0])
            if type(index) is not int or not 0<=index<len(steps):raise ValueError('Invalid plan step')
            item=steps[index]
            if item['status'] != 'pending':
                raise ValueError('Step already attempted; reconcile its outcome before replay')
            item.update(status='running',fingerprint=fingerprint)
            db.execute('UPDATE task_plans SET steps=? WHERE task_id=?',(json.dumps(steps),task_id))

    def reconcile_step(self, task_id, owner, index, fingerprint, resolution, attempt=None):
        """Operator-only decision after inspecting external state; not a model tool.

        'verified' attests that the intended outcome was independently observed;
        'retry' attests replay is safe. Both are exact-attempt, owner-bound decisions.
        """
        if resolution not in {'verified','retry'}:raise ValueError('Invalid resolution')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            task=db.execute('SELECT owner,status,events FROM tasks WHERE id=?',(task_id,)).fetchone()
            if not owner or not task or task[0]!=owner:raise PermissionError('Task unavailable to this owner')
            if task[1]=='running':raise ValueError('Stop the active task before reconciling effects')
            row=db.execute('SELECT steps FROM task_plans WHERE task_id=?',(task_id,)).fetchone()
            if not row:raise ValueError('No active plan')
            steps=json.loads(row[0])
            if type(index) is not int or not 0<=index<len(steps):raise ValueError('Invalid plan step')
            item=steps[index]
            action=db.execute('SELECT attempt FROM task_actions WHERE task_id=? AND fingerprint=?',(task_id,fingerprint)).fetchone()
            if action and action[0]!=attempt:raise ValueError('Current action attempt required')
            if item.get('fingerprint')!=fingerprint or item['status'] not in {'running','blocked','unknown','executed'}:
                raise ValueError('Exact unresolved attempt required')
            item.update(status='verified' if resolution=='verified' else 'pending',
                        reconciliation={'owner':owner,'fingerprint':fingerprint,'resolution':resolution,'at':now()})
            db.execute('UPDATE task_actions SET status=?,updated_at=? WHERE task_id=? AND fingerprint=?',
                       ('verified' if resolution=='verified' else 'retryable',now(),task_id,fingerprint))
            db.execute('UPDATE task_plans SET steps=? WHERE task_id=?',(json.dumps(steps),task_id))
        return steps

    def begin_resume(self, task_id, owner):
        with connect(self.path) as db:
            token=uuid.uuid4().hex
            changed=db.execute("UPDATE tasks SET status='running',updated_at=?,execution_token=? WHERE id=? AND owner=? AND status IN ('interrupted','partial','failed','cancelled')",
                              (now(),token,task_id,owner)).rowcount
            return token if changed else None
