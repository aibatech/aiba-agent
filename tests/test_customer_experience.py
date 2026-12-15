"""Focused standalone UI/API scenarios over existing stores and local workers."""
import base64
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from agent.enhanced_loop import AgentLoop
from api.server import create_app
from tests.test_phase9_loop import make_settings


class CustomerExperienceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.settings=make_settings(Path(self.temp.name).resolve())
        self.loop=AgentLoop(settings=self.settings,interactive=False,start_worker=False)
        self.client=TestClient(create_app(self.loop))
        self.headers={'Authorization':'Bearer '+self.settings.api_token}

    def tearDown(self):
        self.loop.close();self.temp.cleanup()

    def post(self,path,body):
        response=self.client.post('/v1/customer/'+path,json=body,headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def approved(self,path,action,payload):
        body={'workspace':'main','action':action,'payload':payload}
        first=self.post(path,body)
        self.assertEqual(first['status'],'approval_required',first)
        result=self.post(path,{**body,'approved_tools':[r['approval_token'] for r in first['approval_required']]})
        self.assertEqual(result['status'],'complete',result)
        return result['result']

    def register(self):
        return self.approved('manage','register',{'name':'Local demo','role':'Copy fixture, not AI',
            'adapter':{'type':'reference','operation':'copy','text':'Verified fixture deliverable'},
            'capabilities':['submit','results']})['agent_id']

    def test_registration_requires_exact_one_use_owner_approval(self):
        body={'workspace':'main','action':'register','payload':{'name':'Local demo','role':'Copy fixture',
             'adapter':{'type':'reference','operation':'copy','text':'demo'},'capabilities':['submit']}}
        self.assertEqual(self.client.post('/v1/customer/manage',json=body).status_code,401)
        first=self.post('manage',body);token=first['approval_required'][0]['approval_token']
        changed={**body,'payload':{**body['payload'],'name':'Changed destination'},'approved_tools':[token]}
        self.assertEqual(self.post('manage',changed)['status'],'approval_required')
        self.assertEqual(self.post('manage',{**body,'approved_tools':[token]})['status'],'complete')
        self.assertEqual(self.post('manage',{**body,'approved_tools':[token]})['status'],'approval_required')
        state=self.client.get('/v1/customer/workforce',headers=self.headers).json()
        self.assertEqual(len(state['agents']),1)
        self.assertEqual(state['agents'][0]['health'],'unknown')
        self.assertEqual(self.client.post('/v1/customer/manage',json={**body,'owner':'other'},headers=self.headers).status_code,422)

    def test_complete_local_workflow_review_and_replay_fence(self):
        aid=self.register()
        self.approved('manage','policy',{'authority':3,'budget_cents':100,'stopped':False})
        oid=self.approved('workforce','objective',{'description':'Review a local fixture','priority':1})['objective_id']
        task=self.approved('workforce','assign',{'objective_id':oid,'agent_id':aid,'description':'Copy the fixture',
                          'criteria':['Exact fixture deliverable'],'dependencies':[]})['assignment_id']
        self.approved('workforce','contract',{'assignment_id':task,'review_mode':True,'max_cost_cents':0,
                      'timeout_seconds':10,'operation_class':'artifact_only'})
        self.approved('workforce','dispatch',{'assignment_id':task})
        artifacts=self.post('workforce',{'workspace':'main','action':'artifacts','payload':{'assignment_id':task,'include_content':True}})['result']['artifacts']
        self.assertEqual(base64.b64decode(artifacts[0]['untrusted_artifact_base64']),b'Verified fixture deliverable')
        artifact=artifacts[0]
        self.approved('workforce','review',{'assignment_id':task,'attempt':artifact['attempt'],'version':artifact['version'],
                      'sha256':artifact['sha256'],'decision':'accepted','reason':'Exact fixture text independently inspected'})
        state=self.client.get('/v1/customer/workforce',headers=self.headers).json()
        self.assertEqual(state['report']['objectives'][0]['verified'],1)
        self.assertEqual(state['assignments'][0]['status'],'verified_complete')
        self.assertEqual(self.post('workforce',{'workspace':'main','action':'dispatch','payload':{'assignment_id':task}})['status'],'blocked')

    def test_conversation_continuity_and_connector_recovery_status(self):
        class FixtureProvider:
            def complete(self,*args,**kwargs):return {'type':'final','response':'Fixture reply; no live model certification'}
        self.loop.engine.provider=FixtureProvider()
        result=self.post('chat',{'instruction':'Hello','conversation_id':'browser-fixture','input_mode':'voice'})
        self.assertEqual(result['status'],'complete');self.assertEqual(result['input_mode'],'voice')
        history=self.client.get('/v1/customer/conversation?conversation_id=browser-fixture',headers=self.headers).json()['messages']
        self.assertEqual([m['role'] for m in history],['user','assistant'])
        with patch.dict('os.environ',{'AIBA_TELEGRAM_ENABLED':'true','AIBA_TELEGRAM_BOT_TOKEN':'','AIBA_TELEGRAM_ALLOWED_USERS':''}):
            app=create_app(self.loop)
            response=TestClient(app).get('/v1/connectors',headers=self.headers)
            self.assertTrue(response.json()['telegram']['configuration_error'])
            self.assertFalse(response.json()['telegram']['delivery_verified'])

    def test_chat_approval_resumes_without_replaying_the_prompt(self):
        actions=iter([{'type':'tool_call','tool':'write_file','arguments':{'path':'approved.txt','content':'approved fixture'}},
                      {'type':'final','response':'Approval is needed.'},
                      {'type':'tool_call','tool':'write_file','arguments':{'path':'approved.txt','content':'approved fixture'}},
                      {'type':'final','response':'Fixture saved.'}])
        class FixtureProvider:
            def complete(self,*args,**kwargs):return next(actions)
        self.loop.engine.provider=FixtureProvider()
        body={'instruction':'Write the fixture once','conversation_id':'approval-fixture'}
        first=self.post('chat',body)
        self.assertEqual(first['status'],'approval_required',first)
        self.assertFalse((self.settings.workspace_dir/'approved.txt').exists())
        resumed=self.post('chat',{**body,'task_id':first['task_id'],'approved_tools':[r['approval_token'] for r in first['approval_required']]})
        self.assertEqual(resumed['status'],'complete',resumed)
        self.assertEqual((self.settings.workspace_dir/'approved.txt').read_text(),'approved fixture')
        history=self.client.get('/v1/customer/conversation?conversation_id=approval-fixture',headers=self.headers).json()['messages']
        self.assertEqual(sum(m['role']=='user' for m in history),1)
        self.loop.policy.config['tools']['workforce_manage']['enabled']=False
        response=self.client.post('/v1/customer/workforce',headers=self.headers,json={'workspace':'main','action':'objective','payload':{'description':'Should be blocked'}})
        self.assertEqual(response.status_code,403)

    def test_documented_agent_health_probe_requires_destination_bound_approval(self):
        from tests.test_supervision_http import ConnectedAgentTests
        with patch.dict('os.environ',{'AIBA_TEST_AGENT_TOKEN':'disposable-test-value'}):
            adapter,_=ConnectedAgentTests.server(self)
            aid=self.approved('manage','register',{'name':'HTTP fixture','role':'Documented contract fixture',
                'adapter':{'type':'http','endpoint':adapter.endpoint,'credential_env':'AIBA_TEST_AGENT_TOKEN','allow_loopback':True},
                'capabilities':['health','submit','results','status']})['agent_id']
            result=self.approved('manage','probe',{'agent_id':aid})
            self.assertEqual(result['connectivity'],'healthy')
            state=self.client.get('/v1/customer/workforce',headers=self.headers).json()
            self.assertEqual(state['agents'][0]['health'],'healthy')
            self.assertNotIn('disposable-test-value',str(state))

    def test_device_connection_dated_observation_and_exact_emergency_control(self):
        import json,os
        from threading import Thread
        from computer.companion import main,NodeCompanion,make_server
        root=Path(self.temp.name).resolve();directory=root/'node-control';workspace=root/'node-work'
        credential='disposable-node-fixture-'+'x'*32
        with patch.dict(os.environ,{'AIBA_NODE_FIXTURE':credential}):
            main(['--data',str(directory),'init','--owner','default','--workspace',str(workspace),
                  '--credential-env','AIBA_NODE_FIXTURE','--allow','status','--allow','stop'])
            main(['--data',str(directory),'enable'])
            node=NodeCompanion(directory)
            with make_server(node,port=0) as server:
                thread=Thread(target=server.serve_forever);thread.start()
                try:
                    payload={'device_id':'desktop-one','endpoint':'http://127.0.0.1:'+str(server.server_port),
                        'node_id':node.identity[0],'credential_env':'AIBA_NODE_FIXTURE','actions':['status','stop'],'allow_loopback':True}
                    body={'workspace':'main','action':'connect','payload':payload}
                    self.assertEqual(self.client.post('/v1/customer/devices',json=body).status_code,401)
                    self.assertTrue(self.approved('devices','connect',payload)['registered'])
                    listing=self.client.get('/v1/customer/devices',headers=self.headers).json()
                    self.assertTrue(listing['devices'][0]['credential_available'])
                    route='/v1/customer/devices/desktop-one/status'
                    observation=self.client.get(route,headers=self.headers).json()
                    self.assertTrue(observation['ok'])
                    self.assertEqual(observation['result']['observation']['state'],'ready')
                    memory=observation['result']['observation']['resources']['available_memory_bytes']
                    self.assertTrue(memory is None or type(memory) is int and memory>0)
                    self.assertNotIn(credential,json.dumps(observation))
                    with patch('computer.devices.RemoteNodeTransport.call',side_effect=AssertionError('Cache must avoid network')):
                        cached=self.client.get(route,headers=self.headers).json()
                        self.assertTrue(cached['ok']);self.assertTrue(cached['result']['cached'])
                    stopped=self.approved('devices','stop',{'device_id':'desktop-one','operation_id':'customer_stop_123456'})
                    self.assertTrue(stopped['active_execution_stopped'])
                    after=self.client.get(route,headers=self.headers).json()
                    self.assertEqual(after['result']['observation']['state'],'stopped')
                finally:server.shutdown();thread.join(timeout=3)

    def test_private_pairing_exact_review_and_single_use(self):
        import json
        from computer.companion import main,NodeCompanion
        from computer.private_pairing import OneTimeInvitation,encode
        from security.private_file import read_private_text
        root=Path(self.temp.name)
        main(['--data',str(root/'managed'),'init','--owner','default','--workspace',str(root/'work'),'--allow','status'])
        main(['--data',str(root/'managed'),'enable'])
        node=NodeCompanion(root/'managed')
        invite=OneTimeInvitation('desk.owner.ts.net',json.loads(read_private_text(node.config_path)))
        with self.assertRaises(PermissionError):
            invite.claim({**invite.fields,'actions':['status','terminal']},node)
        with patch('computer.private_pairing.time.monotonic',return_value=invite.deadline+1):
            with self.assertRaises(PermissionError):invite.claim(invite.fields,node)
        payload={'device_id':'desk','invitation':encode(invite.fields)}
        def exchange(fields):
            return invite.claim(fields,node)['credential']
        with patch.dict(os.environ,{'AIBA_MASTER_KEY':'test-only-installation-key'}), patch('computer.private_pairing.redeem',side_effect=exchange) as request:
            review=self.post('devices',{'workspace':'main','action':'pair','payload':payload})
            request.assert_not_called()
            self.assertNotIn(invite.fields['code'],str(review))
            self.assertEqual(review['review']['actions'],['status'])
            self.assertTrue(self.approved('devices','pair',payload)['registered'])
            with self.assertRaises(PermissionError):exchange(invite.fields)
            stored=read_private_text(Path(self.loop.settings.data_dir)/'node-devices.json')
            self.assertNotIn(read_private_text(node.directory/'device.key'),stored)
            self.assertNotIn(invite.fields['code'],stored)

    @unittest.skipUnless(os.environ.get('AIBA_NODE_BROWSER_CHECK')=='1','Focused optional browser check')
    def test_node_browser_connection_control_and_mobile_layout(self):
        import json,shutil,socket,threading,time
        import uvicorn
        from playwright.sync_api import sync_playwright
        from computer.companion import main,NodeCompanion,make_server
        root=Path(self.temp.name).resolve();repo=Path(__file__).resolve().parents[1]
        shutil.copytree(repo/'dashboard',self.settings.root_dir/'dashboard')
        shutil.copyfile(repo/'VERSION',self.settings.root_dir/'VERSION')
        self.loop.setup.complete()
        artifacts=Path('certification');artifacts.mkdir(exist_ok=True)
        with patch.dict(os.environ,{'AIBA_NODE_BROWSER_FIXTURE':'disposable-browser-fixture-'+'x'*32}):
            main(['--data',str(root/'node'),'init','--owner','default','--workspace',str(root/'node-work'),
                  '--credential-env','AIBA_NODE_BROWSER_FIXTURE','--allow','status','--allow','stop'])
            main(['--data',str(root/'node'),'enable']);companion=NodeCompanion(root/'node')
            node=make_server(companion,port=0);node_thread=threading.Thread(target=node.serve_forever);node_thread.start()
            sock=socket.socket();sock.bind(('127.0.0.1',0));sock.listen();port=sock.getsockname()[1]
            server=uvicorn.Server(uvicorn.Config(create_app(self.loop),log_level='error',access_log=False))
            thread=threading.Thread(target=lambda:server.run(sockets=[sock]));thread.start()
            try:
                deadline=time.monotonic()+10
                while not server.started and time.monotonic()<deadline:time.sleep(.05)
                self.assertTrue(server.started)
                from tests.node_tls_fixture import private_device
                with private_device(root) as invitation, sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True,executable_path=shutil.which('google-chrome'))
                    try:
                        page=browser.new_page(viewport={'width':1100,'height':850});errors=[]
                        page.on('pageerror',lambda error:errors.append(str(error)))
                        self.assertTrue(page.goto(f'http://127.0.0.1:{port}/').ok)
                        page.locator('#token').fill(self.settings.api_token);page.locator('#connectDashboard').click()
                        page.locator('#nodeSummary').filter(has_text='No devices connected').wait_for()
                        page.get_by_text('Connect AIBA Node',exact=True).click()
                        for name,value in {'nodeDeviceId':'browser-node','nodeEndpoint':f'http://127.0.0.1:{node.server_port}',
                            'nodeIdentity':companion.identity[0],'nodeCredential':'AIBA_NODE_BROWSER_FIXTURE','nodeScopes':'status,stop'}.items():page.locator('#'+name).fill(value)
                        page.locator('#nodeLoopback').check();page.get_by_role('button',name='Review device connection',exact=True).click()
                        page.locator('#nodeApprovalDialog[open]').wait_for();page.locator('#approveNode').click()
                        page.locator('[data-node-state]').filter(has_text='ready').wait_for()
                        page.get_by_role('button',name='Stop device work',exact=True).click()
                        page.locator('#nodeApprovalDialog[open]').wait_for();page.locator('#approveNode').click()
                        page.locator('[data-node-state]').filter(has_text='stopped').wait_for()
                        page.get_by_text('Pair a private device',exact=True).click()
                        page.locator('#pairName').fill('managed-browser')
                        page.locator('#pairInvite').fill(invitation)
                        page.get_by_role('button',name='Review pairing').click()
                        details=page.locator('#nodeApprovalDetails')
                        details.filter(has_text='browser-node.fixture.ts.net').wait_for()
                        self.assertNotIn(invitation,details.inner_text())
                        page.locator('#approveNode').click()
                        managed=page.locator('#nodeList article').filter(has_text='managed-browser')
                        managed.locator('[data-node-state]').filter(has_text='ready').wait_for()
                        page.get_by_text('Choose a device for work',exact=True).click()
                        page.locator('#nodeDisk').fill('1')
                        page.get_by_role('button',name='Find eligible device').click()
                        page.locator('#nodeSelection').filter(has_text='managed-browser').wait_for()
                        managed.get_by_role('button',name='Revoke device').click()
                        page.locator('#nodeApprovalDialog[open]').wait_for();page.locator('#approveNode').click()
                        managed.locator('[data-node-state]').filter(has_text='unavailable').wait_for()
                        page.set_viewport_size({'width':390,'height':844});page.locator('#nodeTitle').scroll_into_view_if_needed()
                        page.screenshot(path=str(artifacts/'node-browser-mobile.png'))
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'))
                        page.locator('#forgetToken').click();self.assertEqual(page.locator('#nodeList').inner_text(),'')
                        self.assertEqual(errors,[])
                        (artifacts/'node-browser.json').write_text(json.dumps({'browser':browser.version,'source':os.environ.get('GITHUB_SHA','local'),
                            'checks':['exact connection approval','ready observation','exact stop approval','stopped observation','private pairing over trusted fixture TLS','resource selection','exact revoke','mobile no overflow','forget clears devices'],
                            'page_errors':errors}),encoding='utf-8')
                    finally:browser.close()
            finally:
                server.should_exit=True;thread.join(10);sock.close()
                node.shutdown();node_thread.join(3);node.server_close()
