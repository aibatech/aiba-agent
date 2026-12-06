import tempfile
import unittest
from pathlib import Path
from agent.enhanced_loop import AgentLoop
from supervision.store import WorkforceStore
from test_phase9_loop import make_settings

class ReportingTests(unittest.TestCase):
    def test_primary_runtime_service_lifecycle_and_optional_nexus_scope(self):
        from dataclasses import replace
        from supervision.actions import WorkforceActions
        from tools.base import ToolResult
        import json
        with tempfile.TemporaryDirectory() as tmp:
            settings=replace(make_settings(Path(tmp)),worker_enabled=True,supervision_enabled=True)
            loop=AgentLoop(settings=settings,interactive=False,start_worker=True)
            try:
                self.assertIsNotNone(loop.supervision_service)
                self.assertTrue(loop.supervision_service.thread.is_alive())
                nexus={'server_id':'owner-configured-nexus','project_id':'test-project'}
                (settings.data_dir/'workforce-nexus.json').write_text(json.dumps({json.dumps(['alice','team'],separators=(',',':')):nexus}))
                calls=[]
                def read(server,tool,args):
                    calls.append((server,tool,args))
                    return ToolResult(True,{'projects':[{'id':'test-project','title':'Approved test'}],'tasks':[]})
                actions=WorkforceActions(settings.data_dir/'workforce.db',lambda:'alice',loop.approvals,call_mcp=read)
                self.assertTrue(actions.act('team','nexus',{}).ok)
                self.assertEqual(calls,[('owner-configured-nexus','read_board',{})])
                self.assertFalse(actions.act('foreign','nexus',{}).ok)
                self.assertEqual(len(calls),1)
                actions.call_mcp=lambda *args:ToolResult(True,{'projects':[None],'tasks':[]})
                self.assertFalse(actions.act('team','nexus',{}).ok)
            finally:loop.close()
            self.assertFalse(loop.supervision_service.thread.is_alive())

    def test_runtime_reporting_is_owner_scoped_and_policy_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            loop=AgentLoop(settings=make_settings(Path(tmp)),interactive=False,start_worker=False)
            try:
                store=WorkforceStore(loop.settings.data_dir/'workforce.db')
                store.register('alice','business','Alice worker','writer','reference',['submit'])
                store.register('bob','private','Bob private worker','writer','reference',['submit'])
                with_user=loop._user_context.set('alice')
                try:
                    discovery=loop.registry.execute('workforce_report',{})
                    self.assertEqual(discovery.output['workspaces'],['business'])
                    report=loop.registry.execute('workforce_report',{'workspace':'business','view':'agents'})
                    self.assertTrue(report.verified)
                    self.assertEqual(report.output['agents'][0]['name'],'Alice worker')
                    self.assertEqual(loop.registry.execute('workforce_report',{'workspace':'private','view':'agents'}).output['agents'],[])
                    self.assertFalse(loop.registry.execute('workforce_report',{'owner':'bob'}).ok)
                    self.assertFalse(loop.registry.execute('workforce_report',{},blocked={'workforce_report'}).ok)
                finally:loop._user_context.reset(with_user)
            finally:loop.close()

    def test_actual_reasoning_loop_uses_workforce_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            loop=AgentLoop(settings=make_settings(Path(tmp)),interactive=False,start_worker=False)
            try:
                store=WorkforceStore(loop.settings.data_dir/'workforce.db')
                store.register('alice','business','Writer','writer','reference',['submit'])
                actions=iter([{'type':'tool_call','tool':'workforce_report','arguments':{'workspace':'business','view':'agents'}},
                              {'type':'final','response':'Your Writer is registered; current health is unknown.'}])
                # Only provider selection is scripted. Runtime, policy, registry and stores are real.
                original=loop.engine.provider.complete
                loop.engine.provider.complete=lambda *a,**k:next(actions)
                try: outcome=loop.handle_result('What are my agents doing?',user_id='alice',propose_skill=False,onboard=False)
                finally:loop.engine.provider.complete=original
                self.assertIn('unknown',outcome['result'])
                self.assertEqual(outcome['status'],'complete')
                self.assertEqual(loop.tasks.actions(outcome['task_id']),[])
            finally:loop.close()
