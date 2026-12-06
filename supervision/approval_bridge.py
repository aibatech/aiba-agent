"""Encrypted delivery of owner-issued exact grants to background supervision.

Only the trusted owner/operator may call issue. This is not an agent capability.
The master key stays outside SQLite; approval tokens are never returned or logged.
"""
import json
import hashlib
import time
from contextlib import contextmanager
from approvals.manager import ApprovalManager
from approvals.store import ApprovalStore
from models.credentials import CredentialCipher
from supervision.database import connect

class ApprovalInbox:
    def __init__(self, path, cipher: CredentialCipher):
        self.path=path; self.cipher=cipher; self.grants=ApprovalStore(path.with_name('approvals.db'))
        with connect(path) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_grants(
                owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
                ciphertext TEXT NOT NULL,PRIMARY KEY(owner,workspace,assignment_id))''')

    @staticmethod
    def principal(owner, workspace):
        return json.dumps(['supervision',owner,workspace],separators=(',',':'))

    def issue(self, runtime, owner, workspace, assignment_id, ttl=300):
        if not self.cipher.available: raise ValueError('Configured credential encryption required')
        args=runtime.operation(owner,workspace,assignment_id)
        fingerprint=ApprovalManager.action_fingerprint('supervision_dispatch',args)
        token=self.grants.issue(self.principal(owner,workspace),fingerprint,ttl)
        encrypted=self.cipher.encrypt(token)
        with connect(self.path) as db:
            db.execute('INSERT INTO workforce_grants VALUES(?,?,?,?) ON CONFLICT(owner,workspace,assignment_id) DO UPDATE SET ciphertext=excluded.ciphertext',
                       (owner,workspace,assignment_id,encrypted))
        return {'assignment_id':assignment_id,'fingerprint':fingerprint,'expires_in_seconds':ttl}

    def available(self, owner, workspace, assignment_id, fingerprint=None):
        if not self.cipher.available:return False
        with connect(self.path) as db:
            row=db.execute('SELECT ciphertext FROM workforce_grants WHERE owner=? AND workspace=? AND assignment_id=?',(owner,workspace,assignment_id)).fetchone()
        if not row:return False
        token=self.cipher.decrypt(row[0])
        if not token:return False
        with connect(self.grants.path) as db:
            return bool(db.execute('SELECT 1 FROM approval_challenges WHERE token_hash=? AND principal=? AND consumed=0 AND expires>? AND (? IS NULL OR fingerprint=?)',
                        (hashlib.sha256(token.encode()).hexdigest(),self.principal(owner,workspace),time.time(),fingerprint,fingerprint)).fetchone())

    def issue_control(self, owner, workspace, assignment_id, operation, ttl=300):
        if not self.cipher.available:raise ValueError('Configured credential encryption required')
        fingerprint=ApprovalManager.action_fingerprint('workforce_action',operation)
        token=self.grants.issue(self.principal(owner,workspace),fingerprint,ttl)
        with connect(self.path) as db:
            db.execute('INSERT INTO workforce_grants VALUES(?,?,?,?) ON CONFLICT(owner,workspace,assignment_id) DO UPDATE SET ciphertext=excluded.ciphertext',
                       (owner,workspace,assignment_id,self.cipher.encrypt(token)))
        return {'assignment_id':assignment_id,'fingerprint':fingerprint,'expires_in_seconds':ttl}

    @contextmanager
    def scope(self, manager, owner, workspace, assignment_id):
        with connect(self.path) as db:
            row=db.execute('SELECT ciphertext FROM workforce_grants WHERE owner=? AND workspace=? AND assignment_id=?',(owner,workspace,assignment_id)).fetchone()
        token=self.cipher.decrypt(row[0]) if row else None
        with manager.request_scope([token] if token else [],principal=self.principal(owner,workspace),store=self.grants):
            yield
