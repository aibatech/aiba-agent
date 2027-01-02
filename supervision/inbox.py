"""Scoped, durable mailboxes for workers that can only initiate connections."""
import base64
import hashlib
import json
import re
import secrets
import time
import uuid
from contextlib import contextmanager

from supervision.database import connect


def _schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS workforce_inbox_keys(
        owner TEXT, workspace TEXT, agent TEXT, generation INTEGER, digest TEXT UNIQUE,
        expires REAL, messaging INTEGER, PRIMARY KEY(owner,workspace,agent))""")
    db.execute("""CREATE TABLE IF NOT EXISTS workforce_inbox(
        seq INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT, workspace TEXT,
        agent TEXT, generation INTEGER, event TEXT UNIQUE, kind TEXT, sender TEXT,
        created REAL, expires REAL, payload TEXT, claim TEXT, result BLOB,
        acknowledged INTEGER DEFAULT 0, request_id TEXT,
        UNIQUE(owner,workspace,sender,request_id))""")
    db.execute("""CREATE INDEX IF NOT EXISTS inbox_pending
        ON workforce_inbox(owner,workspace,agent,generation,acknowledged,seq)""")


def _digest(token):
    if not isinstance(token, str) or not re.fullmatch(r'aibaw_[a-zA-Z0-9_-]{43}', token):
        raise PermissionError('Worker credential required')
    return hashlib.sha256(token.encode()).hexdigest()


def issue(path, owner, workspace, agent, *, ttl=86400, messaging=False):
    """Trusted operator only. Issuing another credential invalidates the previous one."""
    if type(ttl) is not int or not 60 <= ttl <= 2592000 or type(messaging) is not bool:
        raise ValueError('Use a lifetime between one minute and 30 days')
    token = 'aibaw_' + secrets.token_urlsafe(32)
    with connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        _schema(db)
        row = db.execute("""SELECT generation FROM workforce_agents WHERE
            owner=? AND workspace=? AND id=? AND integration='inbox' AND enabled=1""",
            (owner, workspace, agent)).fetchone()
        if not row:
            raise ValueError('Enabled inbox worker required')
        db.execute('INSERT OR REPLACE INTO workforce_inbox_keys VALUES(?,?,?,?,?,?,?)',
                   (owner, workspace, agent, row[0], _digest(token), time.time()+ttl, int(messaging)))
    return token


def _live(db, scope, event):
    return db.execute("""SELECT t.deadline FROM workforce_attempts t
        JOIN workforce_operations o ON o.owner=t.owner AND o.workspace=t.workspace
        AND o.assignment_id=t.assignment_id AND o.attempt=t.token
        JOIN workforce_agents a ON a.owner=o.owner AND a.workspace=o.workspace AND a.id=o.producer
        JOIN workforce_policy p ON p.owner=o.owner AND p.workspace=o.workspace
        LEFT JOIN workforce_deadlines d ON d.owner=t.owner AND d.workspace=t.workspace
        AND d.assignment_id=t.assignment_id
        WHERE (d.deadline IS NULL OR d.deadline>?) AND o.owner=? AND o.workspace=? AND o.producer=? AND o.producer_generation=?
        AND a.enabled=1 AND a.generation=o.producer_generation AND t.token=?
        AND t.state='in_progress' AND t.deadline>? AND p.stopped=0 AND p.authority>=3""",
        (time.time(), *scope, event, time.time())).fetchone()


def provisioned(path, owner, workspace):
    with connect(path) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='workforce_inbox_keys'").fetchone():
            return set()
        return {r[0] for r in db.execute("""SELECT k.agent FROM workforce_inbox_keys k
            JOIN workforce_agents a ON a.owner=k.owner AND a.workspace=k.workspace AND a.id=k.agent
            WHERE k.owner=? AND k.workspace=? AND k.expires>? AND k.generation=a.generation
            AND a.enabled=1 AND a.integration='inbox'""", (owner,workspace,time.time()))}


class Inbox:
    def __init__(self, path, permitted=lambda owner: True):
        self.permitted = permitted
        self.path = path
        with connect(path) as db:
            _schema(db)

    @contextmanager
    def access(self, token, write=False):
        digest = _digest(token)
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            row = db.execute("""SELECT k.owner,k.workspace,k.agent,k.generation,k.messaging
                FROM workforce_inbox_keys k JOIN workforce_agents a
                ON a.owner=k.owner AND a.workspace=k.workspace AND a.id=k.agent
                WHERE k.digest=? AND k.expires>? AND a.generation=k.generation
                AND a.enabled=1 AND a.integration='inbox'""", (digest, time.time())).fetchone()
            if not row or not self.permitted(row[0]):
                raise PermissionError('Worker unavailable')
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='workforce_policy'").fetchone():
                if db.execute('SELECT 1 FROM workforce_policy WHERE owner=? AND workspace=? AND stopped=1',
                              row[:2]).fetchone():
                    raise PermissionError('Stopped')
            yield db, row[:4], bool(row[4])

    def identity(self, token):
        with self.access(token) as (_, scope, messaging):
            return {'agent_id':scope[2], 'messaging':messaging, 'protocol':'aiba-inbox-v1'}

    def events(self, token, after=0):
        with self.access(token) as (db, scope, messaging):
            rows = db.execute("""SELECT seq,event,kind,sender,created,expires,payload
                FROM workforce_inbox WHERE owner=? AND workspace=? AND agent=? AND generation=?
                AND acknowledged=0 AND expires>? AND seq>? AND (kind='task.assigned' OR ?)
                ORDER BY seq""", (*scope, time.time(), after, messaging))
            pending = []
            for n,e,k,s,t,end,data in rows:
                if k=='task.assigned' and not _live(db,scope,e):
                    continue
                pending.append(dict(seq=n, event_id=e, type=k, sender=s, created_at=t, expires_at=end,
                         payload=json.loads(data) if k!='task.assigned' else {}))
                if len(pending)==32:
                    break
            return pending

    def send(self, token, recipient, text, request_id):
        if not isinstance(text,str) or not text.strip() or len(text.encode())>4096:
            raise ValueError('Bounded text required')
        if not re.fullmatch('[0-9a-f]{32}',request_id):
            raise ValueError('Stable request ID required')
        payload = json.dumps({'text':text})
        with self.access(token, True) as (db, scope, messaging):
            owner, workspace, sender, generation = scope
            if not messaging or sender==recipient:
                raise PermissionError('Messaging disabled')
            dest = db.execute("""SELECT k.generation FROM workforce_inbox_keys k
                JOIN workforce_agents a ON a.id=k.agent AND a.workspace=k.workspace AND a.owner=k.owner
                WHERE k.owner=? AND k.workspace=? AND k.agent=? AND k.messaging=1 AND k.expires>?
                AND a.enabled=1 AND k.generation=a.generation""",
                (owner,workspace,recipient,time.time())).fetchone()
            if not dest:
                raise KeyError('Recipient unavailable')
            previous = db.execute("""SELECT event,agent,generation,payload FROM workforce_inbox
                WHERE owner=? AND workspace=? AND sender=? AND request_id=?""",
                (owner,workspace,sender,request_id)).fetchone()
            if previous:
                if previous[1:] != (recipient,dest[0],payload):
                    raise ValueError('Request ID already used')
                return previous[0]
            now = time.time()
            db.execute('DELETE FROM workforce_inbox WHERE expires<?', (now-86400,))
            count = db.execute("""SELECT count(*) FROM workforce_inbox
                WHERE owner=? AND workspace=? AND sender=? AND created>?""",
                (owner,workspace,sender,now-60)).fetchone()[0]
            if count>=30:
                raise ValueError('Message rate exceeded')
            event = uuid.uuid4().hex
            db.execute("""INSERT INTO workforce_inbox
                (owner,workspace,agent,generation,event,kind,sender,created,expires,payload,request_id)
                VALUES(?,?,?,?,?,'message.received',?,?,?,?,?)""",
                (owner,workspace,recipient,dest[0],event,sender,now,now+604800,payload,request_id))
            return event

    def acknowledge(self, token, event):
        with self.access(token, True) as (db, scope, messaging):
            if not messaging or not db.execute("""UPDATE workforce_inbox SET acknowledged=1
                WHERE owner=? AND workspace=? AND agent=? AND generation=? AND event=?
                AND kind='message.received' AND expires>?""", (*scope,event,time.time())).rowcount:
                raise KeyError('Message unavailable')

    def task(self, token, event, claim_id, artifact=None):
        if not re.fullmatch('[0-9a-f]{32}',claim_id):
            raise ValueError('Stable claim ID required')
        with self.access(token, True) as (db, scope, _):
            row = db.execute("""SELECT claim,payload,result FROM workforce_inbox
                WHERE owner=? AND workspace=? AND agent=? AND generation=? AND event=?
                AND kind='task.assigned' AND expires>?""", (*scope,event,time.time())).fetchone()
            if not row or not _live(db,scope,event):
                raise KeyError('Assignment unavailable')
            if row[0] and row[0]!=claim_id:
                raise ValueError('Already claimed')
            if artifact is None:
                if row[2] is not None:
                    raise ValueError('Already submitted')
                db.execute('UPDATE workforce_inbox SET claim=?,acknowledged=1 WHERE event=?',
                           (claim_id,event))
                return json.loads(row[1])
            if not row[0]:
                raise ValueError('Claim before submitting')
            data = base64.b64decode(artifact,validate=True)
            if not 1 <= len(data) <= 1048576 or (row[2] is not None and row[2]!=data):
                raise ValueError('Invalid or conflicting artifact')
            db.execute('UPDATE workforce_inbox SET result=? WHERE event=?',(data,event))
            return {'status':'submitted','event_id':event}


class InboxAdapter:
    """Only the normal Supervisor dispatch path can publish an execution request."""
    binding = {'protocol':'aiba-inbox-v1'}

    def __init__(self, path):
        self.path = path

    def submit(self, assignment, *, idempotency_key, timeout_seconds):
        owner, workspace, agent = (assignment[k] for k in ('owner','workspace','agent_id'))
        event = idempotency_key
        data = json.dumps({k:assignment[k] for k in (
            'assignment_id','description','criteria','dependency_inputs','operation_class','max_cost_cents')})
        if len(data)>2097152:
            raise ValueError('Assignment too large')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            _schema(db)
            key = db.execute("""SELECT generation FROM workforce_inbox_keys
                WHERE owner=? AND workspace=? AND agent=? AND expires>?""",
                (owner,workspace,agent,time.time())).fetchone()
            if not key:
                raise PermissionError('Worker not provisioned')
            scope = (owner, workspace, agent, key[0])
            active = _live(db,scope,event)
            if not active:
                raise PermissionError('Assignment inactive')
            db.execute('DELETE FROM workforce_inbox WHERE expires<?',(time.time()-86400,))
            db.execute("""INSERT INTO workforce_inbox
                (owner,workspace,agent,generation,event,kind,sender,created,expires,payload)
                VALUES(?,?,?,?,?,'task.assigned','supervisor',?,?,?)""",
                (*scope,event,time.time(),active[0],data))
        until = time.monotonic()+timeout_seconds
        while time.monotonic()<until:
            with connect(self.path) as db:
                if not _live(db,scope,event):
                    break
                row = db.execute('SELECT result FROM workforce_inbox WHERE event=?',(event,)).fetchone()
                if row and row[0] is not None:
                    return row[0]
            time.sleep(.15)
        raise TimeoutError('Reconcile this exact attempt before retrying')
