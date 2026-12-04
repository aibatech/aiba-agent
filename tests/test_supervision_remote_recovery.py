"""Real loopback transport interruption/restart/cancellation acceptance.

The worker is a deterministic protocol fixture, not a vendor/AI certification.
"""
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from approvals.manager import ApprovalManager
from supervision.assignments import AssignmentStore
from supervision.http_adapter import HTTPAgentAdapter
from supervision.runtime import Supervisor
from supervision.store import WorkforceStore


class RemoteRecoveryTests(unittest.TestCase):
    def worker(self,cancellable=True):
        records={};posts=[];mode={'state':'in_progress'}
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def reply(self,status,data):
                raw=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
            def do_GET(self):
                if self.headers.get('Authorization')!='Bearer ephemeral': return self.reply(401,{})
                if self.path=='/capabilities':return self.reply(200,{'protocol':'aiba-workforce-v1','capabilities':['submit','status','result']+(['cancel'] if cancellable else [])})
                attempt=self.path.rsplit('/',1)[-1]
                if attempt not in records:return self.reply(404,{})
                data={'id':attempt,'state':mode['state']}
                if mode['state']=='completed':data['artifact_base64']=base64.b64encode(b'Brief with sources').decode()
                self.reply(200,data)
            def do_POST(self):
                if self.headers.get('Authorization')!='Bearer ephemeral':return self.reply(401,{})
                data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                if self.path.endswith('/cancel'):
                    if not cancellable:return self.reply(404,{})
                    mode['state']='cancelled';return self.reply(200,{'id':data['id'],'state':'cancelled'})
                posts.append(data)
                if data['id'] in records and records[data['id']]!=data:return self.reply(409,{})
                records[data['id']]=data
                # Lose the response after recording the side effect, independently of host speed.
                self.close_connection=True
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True);thread.start()
        def close():server.shutdown();server.server_close();thread.join(2)
        self.addCleanup(close)
        return HTTPAgentAdapter(f'http://127.0.0.1:{server.server_port}','AIBA_RECOVERY_TEST_TOKEN',True),mode,posts

    def setup_runtime(self,path,adapter):
        store=WorkforceStore(path);ledger=AssignmentStore(store);approvals=ApprovalManager(interactive=False)
        runtime=Supervisor(ledger,approvals);runtime.policy('owner','team',3,50)
        agent=store.register('owner','team','Writer','Writer','aiba-workforce-v1',['submit','status','results','cancel'])
        objective=ledger.objective('owner','team','Reviewed brief')
        aid=ledger.assign('owner','team',objective,agent,'Write a brief',['Owner reviews sources'])
        runtime.contract('owner','team',aid,None,20,30,adapter.binding,review_mode=True)
        args=runtime.operation('owner','team',aid)
        with approvals.request_scope([ApprovalManager.action_fingerprint('supervision_dispatch',args)]):
            self.assertEqual(runtime.dispatch('owner','team',aid,adapter),'unknown')
        attempt=runtime.report('owner','team')['evidence'][0]['attempt']
        return runtime,approvals,aid,attempt,agent

    def test_lost_response_restart_reconciliation_review_and_no_duplicate_submission(self):
        adapter,mode,posts=self.worker()
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'AIBA_RECOVERY_TEST_TOKEN':'ephemeral'}):
            path=Path(tmp)/'workforce.db'
            _,approvals,aid,attempt,_=self.setup_runtime(path,adapter)
            runtime=Supervisor(AssignmentStore(WorkforceStore(path)),approvals)
            mode['state']='completed'
            self.assertEqual(runtime.reconcile('owner','team',aid,attempt,adapter)['status'],'awaiting_review')
            artifact=runtime.artifacts('owner','team',aid)[0]
            runtime.review('owner','team',aid,attempt,artifact['version'],artifact['sha256'],'accepted','Sources checked',reviewer='owner')
            self.assertEqual(runtime.report('owner','team')['accomplished'],[aid])
            self.assertEqual(len(posts),1)
            with self.assertRaises(ValueError):runtime.reconcile('owner','team',aid,attempt,adapter)
            with self.assertRaises(ValueError):runtime.reconcile('other','team',aid,attempt,adapter)

    def test_deadline_cancel_requires_exact_attempt_deadline_and_runs_once(self):
        adapter,mode,posts=self.worker()
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'AIBA_RECOVERY_TEST_TOKEN':'ephemeral'}):
            runtime,_,aid,attempt,agent=self.setup_runtime(Path(tmp)/'workforce.db',adapter)
            runtime.deadline('owner','team',aid,1)
            runtime.apply_deadline_cancellations('owner','team',{agent:adapter})
            self.assertEqual(mode['state'],'in_progress')
            with self.assertRaises(ValueError):
                runtime.authorize_deadline_cancel('owner','team',aid,attempt,2,adapter)
            runtime.authorize_deadline_cancel('owner','team',aid,attempt,1,adapter)
            runtime.deadline('owner','team',aid,2)
            with self.assertRaisesRegex(ValueError,'already authorized'):
                runtime.authorize_deadline_cancel('owner','team',aid,attempt,2,adapter)
            runtime.apply_deadline_cancellations('owner','team',{agent:adapter})
            self.assertEqual(mode['state'],'in_progress')
            runtime.deadline('owner','team',aid,1)
            runtime.apply_deadline_cancellations('owner','team',{agent:adapter})
            runtime.apply_deadline_cancellations('owner','team',{agent:adapter})
            self.assertEqual(mode['state'],'cancelled')
            outcomes=runtime.report('owner','team')['interventions']
            self.assertEqual([r['decision'] for r in outcomes if r['kind']=='deadline_cancel_outcome'],['confirmed'])
            self.assertEqual(len(posts),1)

    def test_revocation_remains_effective_on_late_reconciliation(self):
        adapter,mode,posts=self.worker()
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'AIBA_RECOVERY_TEST_TOKEN':'ephemeral'}):
            runtime,_,aid,attempt,agent=self.setup_runtime(Path(tmp)/'workforce.db',adapter)
            runtime.assignments.workforce.set_enabled('owner','team',agent,False)
            runtime.assignments.workforce.set_enabled('owner','team',agent,True)
            mode['state']='completed'
            result=runtime.reconcile('owner','team',aid,attempt,adapter)
            self.assertEqual(result['reconciliation'],'authorization_changed')
            self.assertEqual(runtime.artifacts('owner','team',aid),[])
            self.assertEqual(len(posts),1)

    def test_emergency_stop_confirms_supported_cancel_and_reports_unsupported(self):
        for supported in (True,False):
            with self.subTest(supported=supported),tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'AIBA_RECOVERY_TEST_TOKEN':'ephemeral'}):
                adapter,_,posts=self.worker(supported)
                runtime,_,aid,attempt,agent=self.setup_runtime(Path(tmp)/'workforce.db',adapter)
                stopped=runtime.emergency_stop('owner','team',{agent:adapter})
                self.assertEqual(stopped['cancellations'][0]['cancellation'],'confirmed' if supported else 'unsupported')
                self.assertEqual(stopped['possibly_active'],[] if supported else [aid])
                self.assertEqual(len(posts),1)
                self.assertEqual(runtime.report('owner','team')['policy']['committed_cents'],20)  # Unknown external costs remain held.
