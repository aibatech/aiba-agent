"""Focused standalone UI/API scenarios over existing stores and local workers."""
import base64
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

    def test_worker_inbox_and_stop_are_owner_scoped_and_exact(self):
        from agent.subagent_manager import SubagentManager
        previous=self.loop.subagents
        previous.close()
        self.loop.subagents=SubagentManager(previous.store.path,enabled=True)
        mine=self.loop.tasks.create('private prompt',owner='default')
        other=self.loop.tasks.create('private second owner',owner='other')
        db=self.loop.subagents.store
        worker=db.create({'parent_task_id':mine,'objective':'do not expose this worker prompt'})
        foreign=db.create({'parent_task_id':other,'objective':'foreign worker prompt'})
        url='/v1/customer/workers'
        self.assertEqual(self.client.get(url).status_code,401)
        listed=self.client.get(url,headers=self.headers).json()
        self.assertEqual([r['id'] for r in listed['workers']],[worker])
        self.assertNotIn('objective',listed['workers'][0])
        self.assertEqual(self.client.post(url+'/cancel',headers=self.headers,json={'worker_id':foreign}).status_code,404)
        challenge=self.client.post(url+'/cancel',headers=self.headers,json={'worker_id':worker}).json()
        self.assertEqual(challenge['status'],'approval_required')
        self.assertEqual(db.get(worker)['status'],'queued')
        token=challenge['approval_required'][0]['approval_token']
        result=self.client.post(url+'/cancel',headers=self.headers,
                                json={'worker_id':worker,'approved_tools':[token]}).json()
        self.assertEqual(result['result']['state'],'cancelled')
        self.assertEqual(db.get(foreign)['status'],'queued')
        self.assertEqual(self.client.post(url+'/cancel',headers=self.headers,
                            json={'worker_id':worker,'approved_tools':[token]}).status_code,409)

    def test_browser_readiness_requires_owner_and_read_only_browser_permissions(self):
        with patch('diagnostics.browser_readiness.verify_public_browser',return_value={'status':'verified'}) as check:
            url='/v1/diagnostics/browser'
            self.assertEqual(self.client.post(url).status_code,401)
            self.assertEqual(self.client.post(url,headers=self.headers).status_code,403)
            check.assert_not_called()
            for tool in ('browser_status','browser_open','browser_state','browser_page_text'):
                self.loop.policy.config['tools'][tool]={'enabled':True,'requires_approval':False}
            self.loop.runtime_flags['AIBA_BROWSER_ENABLED']=True
            result=self.client.post(url,headers=self.headers)
            self.assertEqual(result.json()['status'],'verified')
            check.assert_called_once()
            self.loop.policy.config['tools']['browser_open']['requires_approval']=True
            self.assertEqual(self.client.post(url,headers=self.headers).status_code,403)
            check.assert_called_once()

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
