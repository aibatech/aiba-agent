"""Real authenticated HTTP protocol integration; workers are deterministic fixtures."""
import base64
import hashlib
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
from supervision.adapter_config import build_adapter, load_config

class ConnectedAgentTests(unittest.TestCase):
    def test_strict_configuration_and_bounded_file(self):
        config={'type':'http','endpoint':'https://agent.example','credential_env':'WORKER_TOKEN'}
        self.assertEqual(build_adapter(config).binding['endpoint'],'https://agent.example')
        for invalid in ({**config,'token':'do-not-store-secrets'}, {**config,'allow_loopback':'false'}, {'type':'unknown'}, []):
            with self.assertRaises(ValueError): build_adapter(invalid)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'adapter.json'
            path.write_text(json.dumps(config),encoding='utf-8')
            self.assertEqual(load_config(path),config)
            path.write_bytes(b' '*65537)
            with self.assertRaises(ValueError):load_config(path)

    def server(self, artifact=b'DONE', capabilities=None, redirect=False, missing=False, vendor=False, vendor_events=False):
        records={}; posts=[];event_state={'emitted':False}
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def respond(self,status,body):
                raw=json.dumps(body).encode(); self.send_response(status)
                self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(raw)))
                self.end_headers(); self.wfile.write(raw)
            def do_GET(self):
                if self.headers.get('Authorization')!='Bearer disposable-test-value': return self.respond(401,{})
                if vendor and self.path=='/v1/models':return self.respond(200,{'data':[{'id':'openclaw/default'}]})
                if vendor and self.path=='/health':return self.respond(200,{'status':'ok'})
                if vendor and self.path=='/v1/runs/run_fixture':return self.respond(200,{'run_id':'run_fixture','status':'running' if vendor_events and not event_state['emitted'] else 'completed','output':artifact.decode()})
                if vendor and self.path=='/v1/runs/run_fixture/events':
                    raw=b'event: tool.started\ndata: {"run_id":"run_fixture","preview":"private-event-preview"}\n\nevent: run.completed\ndata: {"run_id":"run_fixture"}\n\n'
                    event_state['emitted']=True
                    self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
                if self.path=='/capabilities': return self.respond(200,{'protocol':'aiba-workforce-v1','capabilities':capabilities if capabilities is not None else ['submit','status','result']})
                key=self.path.rsplit('/',1)[-1]
                if key not in records: return self.respond(404,{})
                response={'id':key,'state':'completed'}
                if not missing: response['artifact_base64']=base64.b64encode(artifact).decode()
                self.respond(200,response)
            def do_POST(self):
                if self.headers.get('Authorization')!='Bearer disposable-test-value': return self.respond(401,{})
                raw=self.rfile.read(int(self.headers['Content-Length']))
                if redirect:
                    # Drain the request before closing. Windows can reset the
                    # socket with an unread POST body, hiding the intended 307.
                    self.send_response(307)
                    self.send_header('Location','http://127.0.0.1:1/credential-leak')
                    self.send_header('Content-Length','0')
                    self.end_headers()
                    return
                data=json.loads(raw)
                if vendor and self.path=='/v1/chat/completions':
                    posts.append(data)
                    return self.respond(200,{'choices':[{'finish_reason':'stop','message':{'content':artifact.decode()}}]})
                if vendor and self.path=='/v1/runs':
                    posts.append({'payload':data,'idempotency':self.headers.get('Idempotency-Key')})
                    return self.respond(202,{'run_id':'run_fixture','status':'started'})
                records[data['id']]=data; posts.append(data)
                self.respond(202,{'id':data['id'],'state':'acknowledged'})
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True);thread.start()
        def close(): server.shutdown(); server.server_close();thread.join(timeout=2)
        self.addCleanup(close)
        return HTTPAgentAdapter(f'http://127.0.0.1:{server.server_port}','AIBA_TEST_AGENT_TOKEN',True),posts

    def test_documented_vendor_contracts_reuse_transport_and_verification(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'AIBA_TEST_AGENT_TOKEN':'disposable-test-value'}):
            transport,posts=self.server(vendor=True,vendor_events=True)
            store=WorkforceStore(Path(tmp)/'workforce.db'); ledger=AssignmentStore(store)
            approvals=ApprovalManager(interactive=False); runtime=Supervisor(ledger,approvals)
            runtime.policy('owner','team',3,0); objective=ledger.objective('owner','team','Check documented interfaces')
            for vendor in ('openclaw','hermes'):
                config={'type':vendor,'endpoint':transport.endpoint,'credential_env':transport.credential_env,'allow_loopback':True}
                if vendor=='openclaw':config['target']='openclaw/default'
                adapter=build_adapter(config)
                self.assertTrue(adapter.check_health(timeout_seconds=1))
                agent=store.register('owner','team',vendor,'Writer',vendor,['submit','status','results'])
                aid=ledger.assign('owner','team',objective,agent,'Return the complete text',['Exact artifact'])
                runtime.contract('owner','team',aid,hashlib.sha256(b'DONE').hexdigest(),adapter_binding=adapter.binding)
                operation=runtime.operation('owner','team',aid)
                with approvals.request_scope([ApprovalManager.action_fingerprint('supervision_dispatch',operation)]):
                    self.assertEqual(runtime.dispatch('owner','team',aid,adapter),'verified_complete')
                if vendor=='openclaw':
                    self.assertFalse(callable(getattr(adapter,'status',None)))
                    self.assertFalse(callable(getattr(adapter,'cancel',None)))
                    self.assertNotIn('expected_sha256',posts[-1]['messages'][0]['content'])
                else:
                    from supervision.database import connect
                    with connect(runtime.path) as db:
                        self.assertEqual(db.execute('SELECT remote_id FROM workforce_operations WHERE assignment_id=?',(aid,)).fetchone()[0],'run_fixture')
                        progress=db.execute('SELECT evidence FROM workforce_operations WHERE assignment_id=?',(aid,)).fetchone()[0]
                        self.assertIn('tool.started',progress)
                        self.assertNotIn('private-event-preview',progress)
                    self.assertEqual(len(posts[-1]['idempotency']),32)
            self.assertEqual(len(posts),2)  # One execution request per approved assignment.
            # Lost creation ACK: owner-correlated native receipt permits GET-only recovery.
            transport,recovery_posts=self.server(vendor=True)
            adapter=build_adapter({'type':'hermes','endpoint':transport.endpoint,'credential_env':transport.credential_env,'allow_loopback':True})
            agent=store.register('owner','team','Recovered Hermes','Writer','hermes',['submit','status','results'])
            aid=ledger.assign('owner','team',objective,agent,'Complete this exact brief',['Exact artifact'])
            runtime.contract('owner','team',aid,hashlib.sha256(b'DONE').hexdigest(),adapter_binding=adapter.binding)
            from supervision.vendor_adapters import prompt
            import time
            def lose_ack(worker,assignment,*,idempotency_key,timeout_seconds,**callbacks):
                worker.transport._request('POST','/v1/runs',time.monotonic()+timeout_seconds,
                    {'input':prompt(assignment)},{'Idempotency-Key':idempotency_key})
                raise TimeoutError('Lost acknowledgement before correlation was persisted')
            op=runtime.operation('owner','team',aid)
            with patch.object(type(adapter),'submit_managed',lose_ack),approvals.request_scope([ApprovalManager.action_fingerprint('supervision_dispatch',op)]):
                self.assertEqual(runtime.dispatch('owner','team',aid,adapter),'unknown')
            attempt=next(r['attempt'] for r in runtime.report('owner','team')['evidence'] if r['assignment_id']==aid)
            with self.assertRaises(ValueError):runtime.bind_receipt('foreign','team',aid,attempt,'run_fixture','Owner receipt',adapter)
            runtime.bind_receipt('owner','team',aid,attempt,'run_fixture','Owner matched the gateway receipt to this exact idempotency key',adapter)
            self.assertEqual(runtime.reconcile('owner','team',aid,attempt,adapter)['status'],'verified_complete')
            self.assertEqual(recovery_posts[0]['idempotency'],attempt)
            self.assertEqual(len(recovery_posts),1)

    def test_connected_agents_dependency_handoff_and_exact_destination_approval(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'AIBA_TEST_AGENT_TOKEN':'disposable-test-value'}):
            store=WorkforceStore(Path(tmp)/'workforce.db'); ledger=AssignmentStore(store)
            approvals=ApprovalManager(interactive=False); runtime=Supervisor(ledger,approvals)
            runtime.policy('owner','business',3,0)
            objective=ledger.objective('owner','business','Two deliverables')
            one,posts1=self.server(b'RESEARCH');two,posts2=self.server(b'REVIEW')
            ids=[]
            for label,adapter,output in [('Research',one,b'RESEARCH'),('Review',two,b'REVIEW')]:
                agent=store.register('owner','business',label,label,'aiba-workforce-v1',['submit','status','results'])
                aid=ledger.assign('owner','business',objective,agent,label,['Exact independently checked artifact'],ids[-1:])
                runtime.contract('owner','business',aid,hashlib.sha256(output).hexdigest(),adapter_binding=adapter.binding)
                ids.append(aid)
            with self.assertRaises(PermissionError): runtime.dispatch('owner','business',ids[0],two)
            for aid,adapter in zip(ids,(one,two)):
                operation=runtime.operation('owner','business',aid)
                with approvals.request_scope([ApprovalManager.action_fingerprint('supervision_dispatch',operation)]):
                    self.assertEqual(runtime.dispatch('owner','business',aid,adapter),'verified_complete')
            self.assertEqual(len(posts1),1);self.assertEqual(len(posts2),1)
            self.assertEqual(base64.b64decode(posts2[0]['dependency_inputs'][0]['artifact_base64']),b'RESEARCH')
            self.assertEqual(posts2[0]['dependency_inputs'][0]['sha256'],hashlib.sha256(b'RESEARCH').hexdigest())
            self.assertNotIn('expected_sha256',posts1[0]);self.assertNotIn('adapter_binding',posts1[0])
            self.assertEqual(set(runtime.report('owner','business')['accomplished']),set(ids))

    def test_missing_evidence_limited_capability_and_redirect_fail_closed(self):
        assignment={key:[] if key in {'criteria','dependencies'} else 'value' for key in ('owner','workspace','assignment_id','agent_id','description','criteria','dependencies','max_cost_cents')}
        with patch.dict('os.environ',{'AIBA_TEST_AGENT_TOKEN':'disposable-test-value'}):
            limited,posts=self.server(capabilities=['status'])
            with self.assertRaises(ValueError):limited.submit(assignment,idempotency_key='a'*32,timeout_seconds=2)
            self.assertEqual(posts,[])
            missing,_=self.server(missing=True)
            with self.assertRaises(ValueError):missing.submit(assignment,idempotency_key='b'*32,timeout_seconds=2)
            redirected,posts=self.server(redirect=True)
            with self.assertRaisesRegex(RuntimeError,'^Agent request was not accepted$'):
                redirected.submit(assignment,idempotency_key='c'*32,timeout_seconds=2)
            self.assertEqual(posts,[])

    def test_insecure_endpoints_and_revoked_credentials_rejected(self):
        for endpoint in ('http://example.com','http://127.0.0.1:9000','https://user:password@example.com','https://example.com?token=x'):
            with self.assertRaises(ValueError):HTTPAgentAdapter(endpoint,'AIBA_TEST_AGENT_TOKEN')
        adapter,posts=self.server()
        with patch.dict('os.environ',{'AIBA_TEST_AGENT_TOKEN':'revoked'}):
            with self.assertRaises(RuntimeError):adapter.capabilities()
        self.assertEqual(posts,[])
