import hashlib
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from approvals.manager import ApprovalManager
from supervision.store import WorkforceStore
from supervision.assignments import AssignmentStore
from supervision.runtime import Supervisor
from supervision.reference_adapter import ReferenceAdapter

class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.store=WorkforceStore(Path(self.tmp.name)/'operations.db'); self.ledger=AssignmentStore(self.store)
        self.approvals=ApprovalManager(interactive=False); self.runtime=Supervisor(self.ledger,self.approvals)
        self.runtime.policy('owner','team',3,100)
        self.agent=self.store.register('owner','team','Worker','writer','reference',['submit'])
        self.objective=self.ledger.objective('owner','team','Produce exact text')

    def assign(self, text='DONE', dependencies=(), cost=0, agent=None):
        aid=self.ledger.assign('owner','team',self.objective,agent or self.agent,'Produce reviewed text',['Exact complete artifact'],dependencies)
        self.runtime.contract('owner','team',aid,hashlib.sha256(text.encode()).hexdigest(),cost)
        return aid

    def run_approved(self, aid, adapter):
        args=self.runtime.operation('owner','team',aid)
        fingerprint=ApprovalManager.action_fingerprint('supervision_dispatch',args)
        with self.approvals.request_scope([fingerprint]):
            return self.runtime.dispatch('owner','team',aid,adapter)

    def test_two_processes_dependencies_and_restart(self):
        second_agent=self.store.register('owner','team','Reviewer','reviewer','reference',['submit'])
        first=self.assign(); second=self.assign('reviewed',[first],agent=second_agent)
        one=ReferenceAdapter('uppercase','done'); two=ReferenceAdapter('copy','reviewed')
        with self.assertRaises(PermissionError): self.run_approved(second,two)
        self.assertEqual(self.run_approved(first,one),'verified_complete')
        self.runtime=Supervisor(AssignmentStore(WorkforceStore(self.store.path)),self.approvals)
        self.assertEqual(self.run_approved(second,two),'verified_complete')
        self.assertNotEqual(one.pid,two.pid)
        report=self.runtime.report('owner','team')
        self.assertEqual(len(report['accomplished']),2)
        self.assertEqual(len(report['evidence']),2)
        self.assertIsNone(report['performance'][self.agent]['verified_success_rate'])
        self.assertEqual(self.runtime.report('other','team')['evidence'],[])
        with self.assertRaises(ValueError): self.run_approved(first,one)

    def test_false_completion_does_not_release_dependency(self):
        first=self.assign(); self.assign(dependencies=[first])
        self.assertEqual(self.run_approved(first,ReferenceAdapter('copy','wrong')),'failed')
        self.assertEqual(self.ledger.ready('owner','team'),[])

    def test_approval_authority_budget_and_emergency(self):
        aid=self.assign(cost=101)
        with self.assertRaises(PermissionError): self.run_approved(aid,ReferenceAdapter('copy','DONE'))
        aid=self.assign()
        self.runtime.policy('owner','team',2,100)
        with self.assertRaises(PermissionError): self.run_approved(aid,ReferenceAdapter('copy','DONE'))
        self.runtime.policy('owner','team',5,100)
        self.assertEqual(self.runtime.dispatch('owner','team',aid,ReferenceAdapter('copy','DONE')),'blocked')
        aid=self.assign(); self.runtime.emergency_stop('owner','team')
        with self.assertRaises(PermissionError): self.run_approved(aid,ReferenceAdapter('copy','DONE'))

    def test_concurrent_dispatch_is_single_use(self):
        aid=self.assign()
        def dispatch(_):
            try: return self.run_approved(aid,ReferenceAdapter('copy','DONE'))
            except ValueError: return 'already_attempted'
        with ThreadPoolExecutor(max_workers=4) as pool: results=list(pool.map(dispatch,range(8)))
        self.assertEqual(results.count('verified_complete'),1)
        self.assertEqual(results.count('already_attempted'),7)

    def test_timeout_recovery_and_stop_preserve_uncertainty(self):
        aid=self.assign(); runtime=self.runtime
        class Adapter:
            def submit(self, *a, **k):
                with patch('supervision.runtime.time.time',return_value=10**12): self.recovered=runtime.recover('owner','team')
                return b'DONE'
        adapter=Adapter()
        self.assertEqual(self.run_approved(aid,adapter),'unknown')
        self.assertEqual(adapter.recovered,1)
        with self.assertRaises(ValueError): self.run_approved(aid,adapter)
        aid=self.assign()
        class StopAdapter:
            def submit(self,*a,**k):
                self.report=runtime.emergency_stop('owner','team'); return b'DONE'
        stopped=StopAdapter()
        self.assertEqual(self.run_approved(aid,stopped),'unknown')
        self.assertEqual(stopped.report['possibly_active'],[aid])
        self.assertEqual(stopped.report['external_cancellation'],'unsupported')

    def test_changed_approval_operation_cannot_dispatch(self):
        first=self.assign(); second=self.assign()
        args=self.runtime.operation('owner','team',first)
        with self.approvals.request_scope([ApprovalManager.action_fingerprint('supervision_dispatch',args)]):
            self.assertEqual(self.runtime.dispatch('owner','team',second,ReferenceAdapter('copy','DONE')),'blocked')

    def test_blocked_attempt_can_be_reviewed_without_replaying_unknown_effect(self):
        aid=self.assign()
        self.assertEqual(self.runtime.dispatch('owner','team',aid,ReferenceAdapter('copy','DONE')),'blocked')
        attempt=self.runtime.report('owner','team')['evidence'][0]['attempt']
        with self.assertRaises(ValueError): self.runtime.reopen_blocked('other','team',aid,attempt)
        self.runtime.reopen_blocked('owner','team',aid,attempt)
        self.assertEqual(self.run_approved(aid,ReferenceAdapter('copy','DONE')),'verified_complete')
        with self.assertRaises(ValueError): self.runtime.reopen_blocked('owner','team',aid,attempt)
        self.store.delete_scope('owner','team')
        self.assertEqual(self.runtime.report('owner','team')['evidence'],[])
        self.assertIsNone(self.runtime.report('owner','team')['policy'])
