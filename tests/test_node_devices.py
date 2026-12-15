import json
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from types import SimpleNamespace

import test_node_companion as fixture
from agent.tasks import TaskStore
from approvals.manager import ApprovalManager
from approvals.store import ApprovalStore
from computer.companion import NodeCompanion,make_server
from computer.devices import DeviceActions,provision_device
from security.private_file import read_private_text,write_private_text
try:
    from fastapi.testclient import TestClient
except ImportError:
    TestClient=None
from api.product_bridge import create_product_app

class NodeDevicesTests(unittest.TestCase):
    setUp=fixture.NodeCompanionTests.setUp

    def device(self,owner='owner-a'):
        node=NodeCompanion(self.data)
        server=make_server(node,port=0)
        thread=Thread(target=server.serve_forever);thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.bindings=self.data/'node-devices.json'
        provision_device(self.bindings,owner=owner,workspace='team',device_id='desk',
            endpoint='http://127.0.0.1:'+str(server.server_port),node_id=node.identity[0],
            credential_env='AIBA_NODE_TEST_TOKEN',actions=['host_write','host_read','status'],allow_loopback=True)
        approvals=ApprovalManager(interactive=False)
        tasks=TaskStore(self.data/'tasks.db')
        return DeviceActions(self.bindings,lambda:owner,approvals,tasks),approvals

    def test_resource_selection_is_scoped_and_requires_observed_capacity(self):
        devices,_=self.device()
        with tempfile.TemporaryDirectory() as models, patch.dict('os.environ',{'OLLAMA_MODELS':models}):
            manifest=Path(models)/'manifests/registry.ollama.ai/library/example/latest'
            manifest.parent.mkdir(parents=True);manifest.touch()
            result=devices.select('team','host_read',model='example:latest')
            self.assertEqual(result.output['recommendation']['device_id'],'desk')
            for workspace,action,model in [('other','host_read',None),('team','terminal',None),('team','host_read','absent')]:
                self.assertIsNone(devices.select(workspace,action,model=model).output['recommendation'])
            self.assertIsNone(devices.select('team','host_read',min_memory_bytes=2**63).output['recommendation'])

    def test_owner_isolation_and_no_inferred_availability(self):
        actions,approvals=self.device()
        self.assertEqual(actions.report('team').output['devices'][0]['availability'],'unknown until authenticated device observation')
        other=DeviceActions(self.bindings,lambda:'owner-b',approvals,actions.tasks)
        self.assertEqual(other.report('team').output['devices'],[])
        with patch.object(approvals,'approve_exact',return_value=True):
            self.assertFalse(other.act('team','desk','host_write',{'path':'file','content':'bad'},'operation_123456789').ok)
        self.assertFalse((self.workspace/'file').exists())

    def test_exact_approval_and_runtime_journal_block_repeat(self):
        actions,approvals=self.device()
        args={'path':'result.txt','content':'verified'}
        self.assertFalse(actions.act('team','desk','host_write',args,'operation_123456789').ok)
        self.assertFalse((self.workspace/'result.txt').exists())
        with patch.object(approvals,'approve_exact',return_value=True) as grant:
            result=actions.act('team','desk','host_write',args,'operation_123456789')
            self.assertEqual(result.outcome,'verified_success')
            exact=grant.call_args.args[1]
            self.assertEqual(exact['owner'],'owner-a');self.assertIn('binding',exact)
            self.assertEqual(exact['arguments'],args)
            (self.workspace/'result.txt').write_text('later edit')
            repeated=actions.act('team','desk','host_write',args,'operation_123456789')
            self.assertFalse(repeated.ok)
            self.assertEqual((self.workspace/'result.txt').read_text(),'later edit')

    def test_device_rechecks_exact_resource_contract_before_effect(self):
        devices,approvals=self.device()
        args={'path':'over-budget','content':'should not run'}
        requirements={'min_memory_bytes':2**63}
        with patch.object(approvals,'approve_exact',return_value=True) as review:
            result=devices.act('team','desk','host_write',args,'resource_bound_write_1',requirements)
        self.assertEqual(review.call_args.args[1]['requirements'],requirements)
        self.assertFalse(result.ok)
        self.assertFalse((self.workspace/'over-budget').exists())
        self.assertEqual(NodeCompanion(self.data).ledger.get('resource_bound_write_1')['outcome'],'failed')

    def test_reconfiguration_during_approval_refuses_dispatch(self):
        actions,approvals=self.device()
        def change(*args):
            value=json.loads(read_private_text(self.bindings));next(iter(value.values()))['node_id']='changed'
            write_private_text(self.bindings,json.dumps(value));return True
        with patch.object(approvals,'approve_exact',side_effect=change):
            result=actions.act('team','desk','host_write',{'path':'file','content':'bad'},'operation_123456789')
        self.assertFalse(result.ok);self.assertFalse(result.dispatched)
        self.assertFalse((self.workspace/'file').exists())

    def test_lost_response_records_unknown_and_never_reissues(self):
        actions,approvals=self.device()
        with patch.object(approvals,'approve_exact',return_value=True),patch('computer.devices.RemoteNodeTransport.call',side_effect=TimeoutError()) as call:
            first=actions.act('team','desk','host_write',{'path':'file','content':'value'},'operation_123456789')
            self.assertEqual(first.outcome,'unknown')
            again=actions.act('team','desk','host_write',{'path':'file','content':'value'},'operation_123456789')
            self.assertFalse(again.ok);self.assertEqual(call.call_count,1)

    @unittest.skipIf(TestClient is None,"Optional API dependencies unavailable")
    def test_product_api_exact_expiring_approval_and_cross_owner_denial(self):
        actions,approvals=self.device('product:one')
        agent=SimpleNamespace(settings=SimpleNamespace(data_dir=self.data,root_dir=self.data),approvals=approvals,tasks=actions.tasks)
        client=TestClient(create_product_app(agent,'node-test-token',ApprovalStore(self.data/'approvals.db')))
        headers={'Authorization':'Bearer node-test-token','X-AIBA-User-ID':'one'}
        body={'workspace':'team','device_id':'desk','action':'host_write','arguments':{'path':'api.txt','content':'exact'},'operation_id':'operation_api_123456'}
        pending=client.post('/v1/product/devices',headers=headers,json=body).json()
        self.assertEqual(pending['status'],'approval_required')
        token=pending['approval_required'][0]['approval_token']
        changed={**body,'arguments':{'path':'api.txt','content':'different'},'approved_tools':[token]}
        self.assertEqual(client.post('/v1/product/devices',headers=headers,json=changed).json()['status'],'approval_required')
        foreign={**headers,'X-AIBA-User-ID':'two'}
        self.assertEqual(client.post('/v1/product/devices',headers=foreign,json={**body,'approved_tools':[token]}).json()['status'],'blocked')
        accepted=client.post('/v1/product/devices',headers=headers,json={**body,'approved_tools':[token]}).json()
        self.assertEqual(accepted['status'],'complete');self.assertEqual(accepted['outcome'],'verified_success')
        self.assertEqual((self.workspace/'api.txt').read_text(),'exact')

    def test_conversational_registry_consumes_one_destination_bound_grant(self):
        from security.audit import AuditLog
        from security.policy import SecurityPolicy
        from tools.registry import ToolRegistry
        from tools.base import Tool
        actions,approvals=self.device()
        policy_path=self.data/'policy.json'
        write_private_text(policy_path,json.dumps({'version':1,'tools':{'device_action':{'enabled':True,'requires_approval':True}}}))
        registry=ToolRegistry(AuditLog(self.data/'audit.jsonl'),approvals,SecurityPolicy(self.workspace,policy_path))
        registry.register(Tool('device_action','Scoped device action',actions.act,
            {'type':'object','properties':{key:{'type':'object' if key=='arguments' else 'string'} for key in ('workspace','device_id','action','arguments','operation_id')}},handles_approval=True))
        body={'workspace':'team','device_id':'desk','action':'host_write','arguments':{'path':'conversation.txt','content':'exact'},'operation_id':'conversation_123456789'}
        store=ApprovalStore(self.data/'approval-store.db')
        with approvals.request_scope([],principal='owner-a',store=store):
            self.assertFalse(registry.execute('device_action',body).ok)
            pending=approvals.pending_requests()
            self.assertEqual(len(pending),1)
            token=store.issue('owner-a',pending[0]['fingerprint'])
        with approvals.request_scope([token],principal='owner-a',store=store):
            self.assertEqual(registry.execute('device_action',body).outcome,'verified_success')
            self.assertEqual(approvals.pending_requests(),[])
        self.assertEqual((self.workspace/'conversation.txt').read_text(),'exact')

    def test_two_independent_nodes_keep_device_scope_and_operation_identity(self):
        from computer.companion import main
        import os
        actions,approvals=self.device()
        second_data=self.data.parent/'second-node';second_work=self.data.parent/'second-work'
        environment=patch.dict(os.environ,{'AIBA_SECOND_NODE_TOKEN':self.token+'different'})
        environment.start();self.addCleanup(environment.stop)
        main(['--data',str(second_data),'init','--owner','owner-a','--workspace',str(second_work),
              '--credential-env','AIBA_SECOND_NODE_TOKEN','--allow','host_write'])
        main(['--data',str(second_data),'enable'])
        node=NodeCompanion(second_data);server=make_server(node,port=0)
        thread=Thread(target=server.serve_forever);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(thread.join);self.addCleanup(server.shutdown)
        provision_device(self.bindings,owner='owner-a',workspace='team',device_id='second',
            endpoint='http://127.0.0.1:'+str(server.server_port),node_id=node.identity[0],
            credential_env='AIBA_SECOND_NODE_TOKEN',actions=['host_write'],allow_loopback=True)
        self.assertEqual(len(actions.report('team').output['devices']),2)
        with patch.object(approvals,'approve_exact',return_value=True):
            first=actions.act('team','desk','host_write',{'path':'result','content':'first'},'operation_123456789')
            second=actions.act('team','second','host_write',{'path':'result','content':'second'},'operation_123456789')
        self.assertEqual(first.outcome,'verified_success');self.assertEqual(second.outcome,'verified_success')
        self.assertNotEqual(first.evidence['task_id'],second.evidence['task_id'])
        self.assertEqual((self.workspace/'result').read_text(),'first')
        self.assertEqual((second_work/'result').read_text(),'second')

    def test_tool_authority_revoked_during_delegated_approval_prevents_dispatch(self):
        actions,approvals=self.device();allowed=[True]
        actions.permitted=lambda:allowed[0]
        def revoke(*args):allowed[0]=False;return True
        with patch.object(approvals,'approve_exact',side_effect=revoke):
            result=actions.act('team','desk','host_write',{'path':'file','content':'bad'},'operation_123456789')
        self.assertFalse(result.ok);self.assertFalse(result.dispatched)
        self.assertFalse((self.workspace/'file').exists())

    def test_binding_provisioning_respects_offline_profile_maintenance(self):
        from operations.maintenance import ProfileLease,MaintenanceBusy
        path=self.data/'node-devices.json'
        with ProfileLease(self.data):
            with self.assertRaises(MaintenanceBusy):
                provision_device(path,owner='owner-a',workspace='team',device_id='desk',
                    endpoint='https://node.example',node_id='test-node',credential_env='AIBA_NODE_TEST_TOKEN',actions=['status'])
        self.assertFalse(path.exists())
