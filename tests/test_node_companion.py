import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from computer.companion import NodeCompanion, main
from computer.remote_transport import sign_request
from security.private_file import read_private_text,write_private_text
from tools.base import ToolResult

def stalled_desktop(sender,directory,config,action,arguments,capture):
    (directory/'worker-started').touch()
    time.sleep(60)


class NodeCompanionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name).resolve();self.data=root/'data';self.workspace=root/'work'
        self.token='x'*40
        env=patch.dict(os.environ,{'AIBA_NODE_TEST_TOKEN':self.token});env.start();self.addCleanup(env.stop)
        main(['--data',str(self.data),'init','--owner','owner-a','--workspace',str(self.workspace),
              '--credential-env','AIBA_NODE_TEST_TOKEN','--allow','host_write','--allow','host_read',
              '--allow','host_delete','--allow','status'])
        main(['--data',str(self.data),'enable'])
        self.nonce=0

    def call(self,node,operation='operation_123456789',action='host_write',arguments=None):
        self.nonce+=1;ts=int(time.time());nonce=str(self.nonce)
        body=json.dumps({'node_id':node.identity[0],'operation_id':operation,'action':action,'arguments':arguments if arguments is not None else {'path':'note.txt','content':'exact\n'}}).encode()
        headers={'X-AIBA-Timestamp':str(ts),'X-AIBA-Nonce':nonce,
                 'X-AIBA-Signature':sign_request(self.token,'POST','/v1/action',body,ts,nonce)}
        return node.handle(body,headers)

    def test_verified_write_and_duplicate_after_restart_has_no_effect(self):
        result=self.call(NodeCompanion(self.data))
        self.assertEqual(result['outcome'],'verified_success',result)
        self.assertEqual((self.workspace/'note.txt').read_bytes(),b'exact\n')
        (self.workspace/'note.txt').write_text('later edit')
        result=self.call(NodeCompanion(self.data))
        self.assertTrue(result['replayed'])
        self.assertEqual((self.workspace/'note.txt').read_text(),'later edit')
        with self.assertRaises(PermissionError):
            self.call(NodeCompanion(self.data),arguments={'path':'note.txt','content':'different'})
        journal=read_private_text(self.data/'operations.json')
        self.assertNotIn('exact',journal);self.assertNotIn('note.txt',journal)

    def test_exception_after_external_effect_stays_unknown_without_reexecution(self):
        calls=[]
        def lost_ack(*args):calls.append(args);raise TimeoutError()
        self.assertEqual(self.call(NodeCompanion(self.data,lost_ack))['outcome'],'unknown')
        self.assertEqual(self.call(NodeCompanion(self.data,lost_ack))['outcome'],'unknown')
        self.assertEqual(len(calls),1)

    def test_pre_effect_fence_survives_process_death(self):
        class ProcessDied(BaseException):pass
        def die(*args):raise ProcessDied()
        with self.assertRaises(ProcessDied):self.call(NodeCompanion(self.data,die))
        self.assertEqual(self.call(NodeCompanion(self.data))['outcome'],'unknown')
        self.assertFalse((self.workspace/'note.txt').exists())

    def test_stop_and_revocation_observed_by_running_instance(self):
        node=NodeCompanion(self.data)
        main(['--data',str(self.data),'stop'])
        with self.assertRaises(PermissionError):self.call(node)
        main(['--data',str(self.data),'enable'])
        main(['--data',str(self.data),'revoke'])
        main(['--data',str(self.data),'enable'])
        with self.assertRaises(PermissionError):self.call(node)

    def test_scope_and_link_escape_refused(self):
        node=NodeCompanion(self.data)
        for path in ('../outside.txt',str(self.data/'node.json')):
            result=self.call(node,operation='operation_'+str(self.nonce)+'_123456789',arguments={'path':path,'content':'bad'})
            self.assertNotEqual(result['outcome'],'verified_success')
        self.assertFalse((self.workspace.parent/'outside.txt').exists())
        if os.name!='nt':
            (self.workspace/'link').symlink_to(self.data,target_is_directory=True)
            self.call(node,operation='operation_link_12345',arguments={'path':'link/node.json','content':'bad'})
            self.assertEqual(json.loads(read_private_text(self.data/'node.json'))['owner_id'],'owner-a')

    def test_durable_nonce_replay_rejected_after_restart(self):
        node=NodeCompanion(self.data);self.call(node)
        self.nonce=0
        with self.assertRaises(PermissionError):self.call(NodeCompanion(self.data))

    def test_unverifiable_claim_is_not_upgraded(self):
        result=self.call(NodeCompanion(self.data,lambda *args:ToolResult(True,{'claimed':'done'})))
        self.assertEqual(result['outcome'],'reported_success',result)

    def test_root_revalidated_in_host_adapter(self):
        from tools.host_files import HostFiles
        outside=self.workspace.parent/'outside.txt';outside.write_text('private')
        with self.assertRaises(PermissionError):HostFiles(roots=[self.workspace]).read(str(outside))

    def test_actual_loopback_transport_write_read_and_duplicate(self):
        from threading import Thread
        from computer.companion import make_server
        from computer.remote_transport import RemoteNodeTransport
        node=NodeCompanion(self.data)
        with make_server(node,port=0) as server:
            client=RemoteNodeTransport('http://127.0.0.1:'+str(server.server_port),self.token,
                allow_loopback=True,node_id=node.identity[0])
            def call(action,arguments,operation):
                thread=Thread(target=server.handle_request);thread.start()
                try:return client.call(action,arguments,operation_id=operation)
                finally:thread.join(timeout=3)
            result=call('host_write',{'path':'actual.txt','content':'actual transport'},'loopback_write_12345')
            self.assertEqual(result['outcome'],'verified_success',result)
            read=call('host_read',{'path':'actual.txt'},'loopback_read_123456')
            self.assertEqual(read['output']['text'],'actual transport')
            self.assertTrue(call('host_write',{'path':'actual.txt','content':'actual transport'},'loopback_write_12345')['replayed'])

    def test_remote_plaintext_listener_refused(self):
        from computer.companion import make_server
        with self.assertRaises(ValueError):make_server(NodeCompanion(self.data),host='0.0.0.0',port=0)

    def test_terminal_does_not_inherit_node_credential(self):
        import shlex,sys,subprocess
        config=json.loads(read_private_text(self.data/'node.json'))
        config['actions'].append('terminal');write_private_text(self.data/'node.json',json.dumps(config))
        argv=[sys.executable,"-c","import os;print(os.getenv('AIBA_NODE_TEST_TOKEN','absent'))"]
        command=subprocess.list2cmdline(argv) if os.name=="nt" else shlex.join(argv)
        result=self.call(NodeCompanion(self.data),action='terminal',arguments={'command':command})
        self.assertEqual(result['outcome'],'reported_success',result)
        self.assertEqual(result['output']['stdout'].strip(),'absent')

    def test_stop_interrupts_running_command_without_completing_effect(self):
        import shlex,sys,subprocess
        from threading import Thread
        config=json.loads(read_private_text(self.data/'node.json'))
        config['actions'].append('terminal');write_private_text(self.data/'node.json',json.dumps(config))
        argv=[sys.executable,'-c',"from pathlib import Path;import time;Path('started').write_text('yes');time.sleep(10);Path('should-not-exist').write_text('bad')"]
        command=subprocess.list2cmdline(argv) if os.name=='nt' else shlex.join(argv)
        node=NodeCompanion(self.data);results=[]
        thread=Thread(target=lambda:results.append(self.call(node,action='terminal',arguments={'command':command})))
        thread.start()
        deadline=time.monotonic()+5
        while not (self.workspace/'started').exists() and thread.is_alive() and time.monotonic()<deadline:time.sleep(.02)
        self.assertTrue((self.workspace/'started').exists(),results)
        main(['--data',str(self.data),'stop'])
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results[0]['outcome'],'unknown')
        self.assertFalse((self.workspace/'should-not-exist').exists())

    def test_local_command_deadline_keeps_outcome_unknown(self):
        import sys
        from execution.local_process import run_local
        result=run_local([sys.executable,'-c','import time;time.sleep(10)'],self.workspace,.2,{name:os.environ[name] for name in ('PATH','SYSTEMROOT','WINDIR','TEMP','TMP') if name in os.environ},lambda:True)
        self.assertEqual(result.outcome,'unknown')
        self.assertEqual(result.evidence['reason'],'timeout')

    def test_terminal_artifact_readback_rejects_wrong_content(self):
        import shlex,sys,subprocess
        config=json.loads(read_private_text(self.data/'node.json'));config['actions'].append('terminal')
        write_private_text(self.data/'node.json',json.dumps(config))
        argv=[sys.executable,'-c',"from pathlib import Path;Path('artifact').write_text('actual')"]
        command=subprocess.list2cmdline(argv) if os.name=='nt' else shlex.join(argv)
        node=NodeCompanion(self.data)
        result=self.call(node,operation='artifact_match_123456',action='terminal',arguments={
            'command':command,'expected_files':[{'path':'artifact','content':'actual'}]})
        self.assertEqual(result['outcome'],'verified_success',result)
        wrong=self.call(node,operation='artifact_wrong_123456',action='terminal',arguments={
            'command':command,'expected_files':[{'path':'artifact','content':'wrong'}]})
        self.assertEqual(wrong['outcome'],'failed')

    def test_desktop_hotkey_uses_existing_typed_contract(self):
        import test_computer as existing
        from computer.node import ComputerNodeGate
        from computer.controller import ComputerController
        config=json.loads(read_private_text(self.data/'node.json'));config['actions'].append('hotkey')
        write_private_text(self.data/'node.json',json.dumps(config))
        gate=ComputerNodeGate(self.data/'desktop.json',enabled=True);gate.pair('keyboard',capabilities=['keyboard'])
        backend=existing.FakeBackend();node=NodeCompanion(self.data)
        node.desktop=ComputerController(gate,display_backend_factory=lambda:backend)
        result=self.call(node,action='hotkey',arguments={'keys':['ctrl','s']})
        self.assertEqual(result['outcome'],'reported_success',result)
        self.assertEqual(backend.calls[-1][0],'hotkey')

    def test_stop_terminates_stalled_desktop_worker(self):
        from concurrent.futures import ThreadPoolExecutor
        config=json.loads(read_private_text(self.data/'node.json'))
        config['actions'].extend(['hotkey','stop'])
        write_private_text(self.data/'node.json',json.dumps(config))
        node=NodeCompanion(self.data)
        with patch('computer.companion._desktop_worker',stalled_desktop), ThreadPoolExecutor(1) as pool:
            effect=pool.submit(self.call,node,action='hotkey',arguments={'keys':['shift']})
            deadline=time.monotonic()+5
            while not (self.data/'worker-started').exists() and time.monotonic()<deadline:time.sleep(.02)
            self.assertTrue((self.data/'worker-started').exists())
            stop=self.call(node,operation='desktop_stop_123456789',action='stop',arguments={})
            self.assertTrue(stop['output']['active_execution_stopped'])
            self.assertEqual(effect.result(timeout=3)['outcome'],'unknown')

    def test_remote_stop_observes_and_interrupts_active_execution(self):
        import shlex,sys,subprocess
        from threading import Thread
        from computer.companion import make_server
        from computer.remote_transport import RemoteNodeTransport
        config=json.loads(read_private_text(self.data/'node.json'))
        config['actions'].extend(['terminal','stop']);write_private_text(self.data/'node.json',json.dumps(config))
        node=NodeCompanion(self.data)
        with make_server(node,port=0) as server:
            listener=Thread(target=server.serve_forever);listener.start()
            try:
                client=RemoteNodeTransport('http://127.0.0.1:'+str(server.server_port),self.token,allow_loopback=True,node_id=node.identity[0])
                argv=[sys.executable,'-c',"from pathlib import Path;import time;Path('remote-started').write_text('yes');time.sleep(10);Path('remote-finished').write_text('bad')"]
                command=subprocess.list2cmdline(argv) if os.name=='nt' else shlex.join(argv)
                results=[]
                worker=Thread(target=lambda:results.append(client.call('terminal',{'command':command},operation_id='remote_work_123456789')))
                worker.start()
                deadline=time.monotonic()+5
                while not (self.workspace/'remote-started').exists() and worker.is_alive() and time.monotonic()<deadline:time.sleep(.02)
                self.assertTrue((self.workspace/'remote-started').exists(),results)
                active=client.call('status',{},operation_id='remote_status_123456789')
                self.assertEqual(active['output']['active_operation_id'],'remote_work_123456789')
                stopped=client.call('stop',{},operation_id='remote_stop_123456789')
                worker.join(timeout=3)
                self.assertFalse(worker.is_alive())
                self.assertEqual(stopped['outcome'],'verified_success')
                self.assertTrue(stopped['output']['active_execution_stopped'])
                self.assertEqual(results[0]['outcome'],'unknown')
                status=client.call('status',{},operation_id='stopped_status_123456789')
                self.assertFalse(status['output']['available'])
                self.assertFalse((self.workspace/'remote-finished').exists())
            finally:server.shutdown();listener.join(timeout=3)

    def test_status_and_emergency_stop_not_blocked_by_effect_ledger_capacity(self):
        config=json.loads(read_private_text(self.data/'node.json'));config['actions'].append('stop')
        write_private_text(self.data/'node.json',json.dumps(config))
        legacy={str(i):{'outcome':'unknown','state':'attempted','fingerprint':'0'*64,'started_at':0} for i in range(1000)}
        write_private_text(self.data/'operations.json',json.dumps({'operations':legacy,'nonces':{}}))
        node=NodeCompanion(self.data)
        self.assertEqual(node.ledger.unknown(),1000)
        self.assertEqual(self.call(node,action='status',arguments={})['output']['state'],'ready')
        self.assertEqual(self.call(node)['outcome'],'verified_success')
        self.assertEqual(node.ledger.archive(),1)
        backup=self.data.parent/'backup.sqlite'
        node.ledger.backup(backup)
        self.call(node,operation='new_operation_12345678')
        node.ledger.restore(backup)
        self.assertTrue(self.call(NodeCompanion(self.data))['replayed'])
        self.assertTrue(self.call(node,operation='new_operation_12345678')['replayed'])
        stopped=self.call(node,operation='capacity_stop_123456',action='stop',arguments={})
        self.assertEqual(stopped['outcome'],'verified_success')

    def test_version_one_upgrade_preserves_cold_fences_and_replay_nonces(self):
        from sqlite_utils import connect
        from computer.effect_ledger import EffectLedger
        directory=self.data.parent/'old-schema';directory.mkdir()
        record={'state':'finished','started_at':1,'finished_at':2,'outcome':'verified_success','fingerprint':'c'*64}
        with connect(directory/'effects.sqlite') as db:
            db.execute('CREATE TABLE identity (node TEXT PRIMARY KEY, version INTEGER)')
            db.execute('INSERT INTO identity VALUES (?,1)',('legacy',))
            db.execute('CREATE TABLE effects (id TEXT PRIMARY KEY, record TEXT NOT NULL, archived INTEGER DEFAULT 0)')
            db.execute('INSERT INTO effects VALUES (?,?,1)',('old',json.dumps(record)))
            db.execute('CREATE TABLE nonces (id TEXT PRIMARY KEY, expiry INTEGER NOT NULL)')
            db.execute('INSERT INTO nonces VALUES (?,?)',('digest',int(time.time())+30))
        write_private_text(directory/'operations.json',json.dumps({'ledger_version':1}))
        ledger=EffectLedger(directory,'legacy')
        self.assertEqual(ledger.archive(),0)
        self.assertEqual(ledger.get('old'),record)
        with self.assertRaises(PermissionError):ledger.nonce('digest',int(time.time())+30,int(time.time()))
        with self.assertRaises(PermissionError):ledger.start('old',record)

    def test_conflicting_restore_rolls_back_every_import(self):
        node=NodeCompanion(self.data);self.call(node)
        snapshot=self.data.parent/'snapshot';node.ledger.backup(snapshot)
        original=node.ledger.get('operation_123456789')
        from sqlite_utils import connect
        with connect(snapshot) as db:
            db.execute('DELETE FROM effects')
            db.execute('INSERT INTO effects(id,record) VALUES (?,?)',('backup_only_operation',json.dumps(original)))
            db.execute('INSERT INTO effects(id,record) VALUES (?,?)',('operation_123456789',json.dumps({**original,'fingerprint':'0'*64})))
        with self.assertRaises(ValueError):node.ledger.restore(snapshot)
        self.assertIsNone(node.ledger.get('backup_only_operation'))
        self.assertEqual(node.ledger.get('operation_123456789'),original)

    def test_recovery_into_fresh_identity_retains_outcomes_and_rejects_old_target(self):
        node=NodeCompanion(self.data)
        self.call(node)
        snapshot=self.data.parent/'snapshot'
        node.ledger.backup(snapshot)
        fresh=self.data.parent/'fresh'
        main(['--data',str(fresh),'init','--owner','owner-a','--workspace',str(self.workspace),'--allow','status'])
        main(['--data',str(fresh),'ledger-recover',str(snapshot),'--retired-node',node.identity[0]])
        restored=NodeCompanion(fresh)
        self.assertNotEqual(node.identity[0],restored.identity[0])
        self.assertEqual(restored.ledger.get('operation_123456789')['outcome'],'verified_success')
        with self.assertRaises(ValueError):restored.ledger.restore(snapshot)
        with self.assertRaises(ValueError):restored.ledger.restore(snapshot,retired_node=node.identity[0])

    def test_signed_request_for_another_node_is_refused_before_effect(self):
        from threading import Thread
        from computer.companion import make_server
        from computer.remote_transport import RemoteNodeTransport
        first=NodeCompanion(self.data)
        second_data=self.data.parent/'other-node';second_work=self.data.parent/'other-work'
        main(['--data',str(second_data),'init','--owner','owner-a','--workspace',str(second_work),
              '--credential-env','AIBA_NODE_TEST_TOKEN','--allow','host_write'])
        main(['--data',str(second_data),'enable'])
        second=NodeCompanion(second_data)
        with make_server(second,port=0) as server:
            thread=Thread(target=server.handle_request);thread.start()
            try:
                # Same credential deliberately reused: only the intended peer ID
                # distinguishes this mistaken destination before any host effect.
                client=RemoteNodeTransport('http://127.0.0.1:'+str(server.server_port),self.token,
                    allow_loopback=True,node_id=first.identity[0])
                with self.assertRaises(PermissionError):
                    client.call('host_write',{'path':'wrong-device','content':'must not write'},operation_id='wrong_node_123456789')
            finally:thread.join(timeout=3)
        self.assertFalse((second_work/'wrong-device').exists())
        self.assertIsNone(second.ledger.get('operation_123456789'))
