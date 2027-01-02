"""Real worker routes, profile database, approvals and supervisor. No model calls."""
import base64
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import hashlib
from pathlib import Path
import tempfile
import time
import unittest
import uuid

from fastapi.testclient import TestClient
from agent.enhanced_loop import AgentLoop
from api.server import create_app
from supervision.adapter_config import build_adapter
from supervision.assignments import AssignmentStore
from supervision.inbox import Inbox, issue
from supervision.runtime import Supervisor
from supervision.store import WorkforceStore
from tests.test_phase9_loop import make_settings


class InboxTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        settings = replace(make_settings(Path(tmp.name).resolve()), supervision_enabled=True)
        self.loop = AgentLoop(settings=settings,interactive=False,start_worker=False)
        self.addCleanup(self.loop.close)
        self.client = TestClient(create_app(self.loop))
        self.addCleanup(self.client.close)
        self.path = settings.data_dir/'workforce.db'
        self.store = WorkforceStore(self.path)
        self.ledger = AssignmentStore(self.store)
        self.runtime = Supervisor(self.ledger,self.loop.approvals)
        self.scope = ('default','main')
        self.runtime.policy(*self.scope,3,100)
        self.a,self.ta = self.worker()
        self.b,self.tb = self.worker()
        self.endpoint = '/v1/worker'

    def worker(self, scope=None, messaging=True):
        scope = scope or self.scope
        agent = self.store.register(*scope,'Worker','editor','inbox',['submit','results'])
        return agent,issue(self.path,*scope,agent,messaging=messaging)

    def headers(self, token):
        return {'Authorization':'Bearer '+token}

    def api(self, token, suffix, data=None):
        path = self.endpoint+suffix
        if data is None:
            return self.client.get(path,headers=self.headers(token))
        return self.client.post(path,headers=self.headers(token),json=data)

    def test_scope_deduplication_restart_ack_and_revocation(self):
        other,_ = self.worker(('default','foreign'))
        foreign,_ = self.worker(('foreign','main'))
        private,_ = self.worker(messaging=False)
        msg = {'recipient':self.b,'request_id':uuid.uuid4().hex,'text':'Review the draft'}
        for invalid in (other,foreign,private):
            self.assertEqual(self.api(self.ta,'/messages',{**msg,'recipient':invalid}).status_code,404)
        self.assertEqual(self.api(self.ta,'/messages',{**msg,'sender':self.b}).status_code,422)
        event = self.api(self.ta,'/messages',msg).json()['event_id']
        self.assertEqual(self.api(self.ta,'/messages',msg).json()['event_id'],event)
        self.assertEqual(self.api(self.ta,'/messages',{**msg,'text':'different'}).status_code,400)
        records = Inbox(self.path).events(self.tb)
        self.assertEqual([i['sender'] for i in records],[self.a])
        self.assertEqual(self.api(self.ta,f'/messages/{event}/ack',{}).status_code,404)
        self.assertTrue(self.api(self.tb,f'/messages/{event}/ack',{}).json()['acknowledged'])
        self.assertEqual(Inbox(self.path).events(self.tb),[])
        self.store.set_enabled(*self.scope,self.b,False)
        self.store.set_enabled(*self.scope,self.b,True)
        self.assertEqual(self.api(self.tb,'/events').status_code,403)

    def test_rotation_emergency_stop_owner_token_and_websocket(self):
        self.assertEqual(self.api(self.loop.settings.api_token,'/events').status_code,401)
        new = issue(self.path,*self.scope,self.a,messaging=True)
        self.assertEqual(self.api(self.ta,'/events').status_code,403)
        msg = {'recipient':self.a,'request_id':uuid.uuid4().hex,'text':'Update'}
        sent = self.api(self.tb,'/messages',msg).json()
        with self.client.websocket_connect(self.endpoint+'/ws',headers=self.headers(new)) as ws:
            self.assertEqual(ws.receive_json()['event_id'],sent['event_id'])
        self.runtime.emergency_stop(*self.scope)
        self.assertEqual(self.api(new,'/events').status_code,403)

    def test_restore_cannot_reactivate_credentials(self):
        from operations.backup import BackupManager
        from supervision.inbox import provisioned
        self.loop.close()
        manager = BackupManager(self.path.parent)
        self.assertIn(self.a,provisioned(self.path,*self.scope))
        bid = manager.create()['backup_id']
        self.store.set_enabled(*self.scope,self.a,False)
        manager.restore(bid,bid)
        self.assertFalse(provisioned(self.path,*self.scope))
        self.store.set_enabled(*self.scope,self.a,True)
        self.assertEqual(self.api(self.ta,'/identity').status_code,403)
        fresh = issue(self.path,*self.scope,self.a)
        self.assertEqual(self.api(fresh,'/identity').status_code,200)

    def test_erasure_removes_only_selected_owner_mail(self):
        from privacy.erasure import OwnerErasure
        from supervision.database import connect
        other,token=self.worker(('foreign','main'))
        board=Inbox(self.path)
        board.send(self.ta,self.b,'private',uuid.uuid4().hex)
        self.loop.close()
        erasure=OwnerErasure(self.path.parent)
        erasure.erase('default',erasure.preview('default')['confirmation'])
        with connect(self.path) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM workforce_inbox').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT agent FROM workforce_inbox_keys').fetchall(),[(other,)])
        self.assertEqual(board.identity(token)['agent_id'],other)

    def dispatch(self, artifact, approved=True):
        adapter = build_adapter({'type':'inbox'},path=self.path)
        oid = self.ledger.objective(*self.scope,'Publish only accepted work')
        aid = self.ledger.assign(*self.scope,oid,self.a,'Write text',['Exact artifact'])
        self.runtime.contract(*self.scope,aid,hashlib.sha256(b'correct').hexdigest(),
                              timeout_seconds=8,adapter_binding=adapter.binding)
        def run():
            fp = self.loop.approvals.action_fingerprint('supervision_dispatch',self.runtime.operation(*self.scope,aid))
            with self.loop.approvals.request_scope([fp] if approved else []):
                return self.runtime.dispatch(*self.scope,aid,adapter)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(run)
            if not approved:
                self.assertEqual(future.result(),'blocked')
                self.assertEqual(Inbox(self.path).events(self.ta),[])
                return
            deadline = time.monotonic()+4
            while time.monotonic()<deadline:
                items = self.api(self.ta,'/events').json()['events']
                if items or future.done():
                    break
                time.sleep(.03)
            self.assertTrue(items)
            event = items[0]['event_id']
            claim = {'claim_id':uuid.uuid4().hex}
            prefix = f'/tasks/{event}'
            self.assertEqual(self.api(self.tb,prefix+'/claim',claim).status_code,404)
            task = self.api(self.ta,prefix+'/claim',claim).json()
            self.assertEqual(task['assignment_id'],aid)
            self.assertNotIn('expected_sha256',task)
            self.assertEqual(self.api(self.ta,prefix+'/claim',claim).json(),task)
            self.assertEqual(self.api(self.ta,prefix+'/claim',{'claim_id':uuid.uuid4().hex}).status_code,400)
            body = {**claim,'artifact_base64':base64.b64encode(artifact).decode()}
            self.assertEqual(self.api(self.ta,prefix+'/result',{**body,'verified':True}).status_code,422)
            self.assertEqual(self.api(self.ta,prefix+'/result',body).json()['status'],'submitted')
            return future.result()

    def test_verified_artifact_and_rejected_claim(self):
        self.assertEqual(self.dispatch(b'correct'),'verified_complete')

    def test_incorrect_artifact_cannot_complete(self):
        self.assertEqual(self.dispatch(b'wrong'),'failed')

    def test_no_delivery_before_owner_approval(self):
        self.dispatch(b'',approved=False)
