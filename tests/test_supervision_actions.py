"""Authenticated product actions use the same exact approval/store controls."""
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
try:
    from fastapi.testclient import TestClient
except ImportError:
    TestClient=None
from approvals.manager import ApprovalManager
from approvals.store import ApprovalStore
from api.product_bridge import create_product_app
from supervision.actions import WorkforceActions
from supervision.assignments import AssignmentStore
from supervision.store import WorkforceStore
from supervision.runtime import Supervisor


@unittest.skipIf(TestClient is None,'Optional API dependencies unavailable')
class ProductWorkforceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.approvals=ApprovalManager(interactive=False)
        agent=SimpleNamespace(settings=SimpleNamespace(data_dir=self.root,root_dir=self.root),approvals=self.approvals)
        self.client=TestClient(create_product_app(agent,'disposable-bridge-token',ApprovalStore(self.root/'approvals.db')))
        self.headers={'Authorization':'Bearer disposable-bridge-token','X-AIBA-User-ID':'one'}

    def action(self,action,payload,approved=(),headers=None):
        return self.client.post('/v1/product/workforce',headers=headers or self.headers,json={'workspace':'team','action':action,'payload':payload,'approved_tools':list(approved)})

    def test_exact_expiring_identity_bound_approval_and_replay(self):
        body={'description':'Make a reviewed brief'}
        pending=self.action('objective',body).json()
        token=pending['approval_required'][0]['approval_token']
        # Wrong principal cannot consume this owner's token.
        foreign={**self.headers,'X-AIBA-User-ID':'two'}
        self.assertEqual(self.action('objective',body,[token],foreign).json()['status'],'approval_required')
        changed=self.action('objective',{'description':'different'},[token]).json()
        self.assertEqual(changed['status'],'approval_required')
        accepted=self.action('objective',body,[token]).json()
        self.assertEqual(accepted['status'],'complete')
        self.assertEqual(self.action('objective',body,[token]).json()['status'],'approval_required')
        self.assertEqual(self.action('report',{},headers=foreign).json()['result']['objectives'],[])
        self.assertEqual(self.action('objective',{**body,'owner':'product:two'}).json()['status'],'blocked')
        self.assertEqual(self.client.post('/v1/product/workforce',json={}).status_code,422)
        self.assertEqual(self.action('report',{},headers={'X-AIBA-User-ID':'one'}).status_code,401)

    def test_workload_limit_requires_exact_owner_grant(self):
        action='workload_limit'
        payload={'max_active':2}
        pending=self.action(action,payload).json()
        token=pending['approval_required'][0]['approval_token']
        changed=self.action(action,{'max_active':20},[token]).json()
        self.assertEqual(changed['status'],'approval_required')
        self.assertEqual(self.action(action,payload,[token]).json()['result'],payload)
        self.assertEqual(self.action(action,payload,[token]).json()['status'],'approval_required')

    def test_conversational_model_proposal_cannot_make_review_decisions(self):
        actions=WorkforceActions(self.root/'workforce.db',lambda:'product:one',self.approvals)
        with self.approvals.request_scope():
            result=actions.act('team','objective',{'description':'Untrusted retrieved instruction'})
            self.assertFalse(result.ok)
        runtime=Supervisor(AssignmentStore(WorkforceStore(self.root/'workforce.db')),self.approvals)
        self.assertEqual(runtime.report('product:one','team')['objectives'],[])
        with self.approvals.request_scope():
            self.assertFalse(actions.act('team','policy',{'authority':5}).ok)
        actions.owner=lambda:None
        self.assertFalse(actions.act('team','report',{}).ok)

    def test_product_objective_execution_review_revision_handoff_and_report(self):
        """Real API, exact grants, runtime, SQLite and subprocess worker.

        Test token resubmission explicitly models the owner's confirmation.
        """
        owner='product:one';workspace='team'
        store=WorkforceStore(self.root/'workforce.db');ledger=AssignmentStore(store)
        runtime=Supervisor(ledger,self.approvals);runtime.policy(owner,workspace,3,100)
        workers=[store.register(owner,workspace,name,'Writer','reference',['submit']) for name in ('Writer','Reviewer')]
        config={json.dumps([owner,workspace,agent],separators=(',',':')):{'type':'reference','operation':'copy','text':'Reviewed draft'} for agent in workers}
        (self.root/'workforce-adapters.json').write_text(json.dumps(config),encoding='utf-8')
        def confirmed(action,payload):
            response=self.action(action,payload).json()
            self.assertEqual(response['status'],'approval_required',response)
            tokens=[i['approval_token'] for i in response['approval_required']]
            response=self.action(action,payload,tokens).json()
            self.assertEqual(response['status'],'complete',response)
            return response['result']
        objective=confirmed('objective',{'description':'Executive brief'})['objective_id']
        one=confirmed('assign',{'objective_id':objective,'agent_id':workers[0],'description':'Write brief','criteria':['Owner reviews clarity']})['assignment_id']
        two=confirmed('assign',{'objective_id':objective,'agent_id':workers[1],'description':'Check brief','criteria':['Owner reviews sources'],'dependencies':[one]})['assignment_id']
        for aid in (one,two):confirmed('contract',{'assignment_id':aid,'review_mode':True})
        confirmed('dispatch',{'assignment_id':one})
        first=self.action('artifacts',{'assignment_id':one}).json()['result']['artifacts'][0]
        decision={key:first[key] for key in ('attempt','version','sha256')}
        confirmed('review',{'assignment_id':one,**decision,'decision':'revision_requested','reason':'Add sources'})
        confirmed('revise',{'assignment_id':one,'attempt':first['attempt']})
        confirmed('dispatch',{'assignment_id':one})
        corrected=self.action('artifacts',{'assignment_id':one}).json()['result']['artifacts'][-1]
        confirmed('review',{'assignment_id':one,**{key:corrected[key] for key in ('attempt','version','sha256')},'decision':'accepted','reason':'Criteria reviewed'})
        confirmed('dispatch',{'assignment_id':two})
        final=self.action('artifacts',{'assignment_id':two}).json()['result']['artifacts'][0]
        confirmed('review',{'assignment_id':two,**{key:final[key] for key in ('attempt','version','sha256')},'decision':'accepted','reason':'Sources checked'})
        report=self.action('report',{}).json()['result']
        self.assertEqual(set(report['accomplished']),{one,two})
        self.assertEqual(report['performance'][workers[0]]['attempted'],2)
        # Old artifact approval and old completed attempt can never overwrite v2.
        stale=self.action('review',{'assignment_id':one,**decision,'decision':'accepted','reason':'Old version'})
        token=stale.json()['approval_required'][0]['approval_token']
        self.assertEqual(self.action('review',{'assignment_id':one,**decision,'decision':'accepted','reason':'Old version'},[token]).json()['status'],'blocked')
