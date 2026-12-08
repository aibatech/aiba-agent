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

    def assign(self, text='DONE', dependencies=(), cost=0, agent=None, operation_class='external_effects'):
        aid=self.ledger.assign('owner','team',self.objective,agent or self.agent,'Produce reviewed text',['Exact complete artifact'],dependencies)
        self.runtime.contract('owner','team',aid,hashlib.sha256(text.encode()).hexdigest(),cost,operation_class=operation_class)
        return aid

    def run_approved(self, aid, adapter):
        args=self.runtime.operation('owner','team',aid)
        fingerprint=ApprovalManager.action_fingerprint('supervision_dispatch',args)
        with self.approvals.request_scope([fingerprint]):
            return self.runtime.dispatch('owner','team',aid,adapter)

    def test_ready_queue_honors_owner_priority_then_creation_order(self):
        low=self.ledger.objective('owner','team','Routine',5)
        high=self.ledger.objective('owner','team','Urgent',1)
        def create(oid):
            return self.ledger.assign('owner','team',oid,self.agent,'Work',['Owner reviews'])
        last=create(low); first=create(high); second=create(high)
        self.assertEqual([item['id'] for item in self.ledger.ready('owner','team')],[first,second,last])

    def test_expired_authorization_refunds_once_and_never_calls_worker(self):
        aid=self.assign(cost=25)
        def expire(*args):
            with patch('supervision.runtime.time.time',return_value=10**12):
                self.assertEqual(self.runtime.recover('owner','team'),1)
                self.assertEqual(self.runtime.recover('owner','team'),0)
            return True
        adapter=ReferenceAdapter('copy','DONE')
        with patch.object(self.approvals,'approve_exact',side_effect=expire):
            self.assertEqual(self.runtime.dispatch('owner','team',aid,adapter),'blocked')
        report=self.runtime.report('owner','team')
        self.assertEqual(report['policy']['committed_cents'],0)
        self.runtime.reopen_blocked('owner','team',aid,report['evidence'][0]['attempt'])
        self.assertEqual(self.run_approved(aid,adapter),'verified_complete')

    def test_removed_adapter_never_hides_expired_work_or_replays_it(self):
        from runtime.events import EventBus
        from supervision.database import connect
        from supervision.service import SupervisionService
        aid=self.assign(cost=15)
        adapter=ReferenceAdapter('copy','DONE')
        store=self.ledger
        events=EventBus();briefings=[];events.subscribe('workforce_briefing',briefings.append)
        service=SupervisionService(self.store.path,events,runtime=self.runtime,configured_adapters={})
        self.addCleanup(service.stop)
        def finish_after_lost_configuration(*args, **kwargs):
            with connect(self.store.path) as db:
                db.execute("UPDATE workforce_attempts SET deadline=0 WHERE assignment_id=?",(aid,))
            self.assertEqual(store.list('owner','team')[0]['status'],'in_progress')
            service.tick()
            self.assertEqual(store.list('owner','team')[0]['status'],'unknown')
            return b'DONE'
        with patch.object(adapter,'submit',side_effect=finish_after_lost_configuration) as submit:
            self.assertEqual(self.run_approved(aid,adapter),'unknown')
            service.tick()
            submit.assert_called_once()
        self.assertEqual(self.runtime.report('owner','team')['policy']['committed_cents'],15)
        self.assertTrue(any(item.get('risk')=='unknown' for event in briefings for item in event['attention']))
        self.assertEqual(service.jobs,{})

    def test_adapter_config_failure_still_monitors_only_the_cli_scope(self):
        from runtime.events import EventBus
        from supervision.service import SupervisionService
        self.ledger.objective('other','team','Leave another owner untouched')
        events=EventBus();status=[];events.subscribe('workforce_service_status',status.append)
        service=SupervisionService(self.store.path,events,runtime=self.runtime,scope=('owner','team'))
        self.addCleanup(service.stop)
        with patch.object(service,'_configuration',side_effect=ValueError('invalid config including private values')), \
                patch.object(self.runtime,'monitor',wraps=self.runtime.monitor) as monitor:
            service.tick();service.tick()
            self.assertEqual([call.args for call in monitor.call_args_list],[('owner','team'),('owner','team')])
        self.assertEqual(len(status),1)
        self.assertEqual(status[0]['status'],'adapter_configuration_unavailable')
        self.assertNotIn('private values',str(status))

    def test_durable_scope_keyset_rotation_is_bounded_and_wraps(self):
        from runtime.events import EventBus
        from supervision.service import SupervisionService
        for i in range(18):self.ledger.objective(f'owner-{i:02d}','team','Local recovery scope')
        service=SupervisionService(self.store.path,EventBus(),runtime=self.runtime,configured_adapters={})
        self.addCleanup(service.stop)
        groups=[service._local_groups() for _ in range(4)]
        self.assertEqual([len(group) for group in groups],[8,8,3,8])
        self.assertEqual(groups[0],groups[3])
        self.assertEqual(len(set(sum(groups[:3],[]))),19)

    def test_replacement_needs_matching_attempt_new_contract_and_new_grant(self):
        aid=self.assign(cost=10)
        adapter=ReferenceAdapter('copy','DONE')
        self.assertEqual(self.runtime.dispatch('owner','team',aid,adapter),'blocked')
        attempt=self.runtime.report('owner','team')['evidence'][0]['attempt']
        new=self.store.register('owner','team','Second','writer','reference',['submit'])
        with self.assertRaises(ValueError): self.runtime.reassign('owner','team',aid,'stale',new,'Change owner')
        self.runtime.reassign('owner','team',aid,attempt,new,'Unstarted work; original agent unavailable')
        with self.assertRaises(ValueError): self.runtime.operation('owner','team',aid)
        self.runtime.contract('owner','team',aid,hashlib.sha256(b'DONE').hexdigest(),10)
        op=self.runtime.operation('owner','team',aid)
        self.assertEqual((op['agent_id'],op['revision']),(new,1))
        self.assertEqual(self.run_approved(aid,adapter),'verified_complete')
        self.assertEqual(self.runtime.report('owner','team')['policy']['committed_cents'],10)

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

    def test_dependency_integrity_failure_refunds_before_remote_handoff(self):
        from supervision.database import connect
        first=self.assign()
        self.run_approved(first,ReferenceAdapter('copy','DONE'))
        next_id=self.assign(dependencies=[first],cost=35)
        with connect(self.store.path) as db:
            db.execute('UPDATE workforce_versions SET content=? WHERE assignment_id=?',(b'corrupt',first))
        adapter=ReferenceAdapter('copy','DONE')
        with patch.object(adapter,'submit') as send:
            self.assertEqual(self.run_approved(next_id,adapter),'blocked')
            send.assert_not_called()
        report=self.runtime.report('owner','team')
        self.assertEqual(report['policy']['committed_cents'],0)
        self.assertEqual(next(c for c in report['costs'] if c['assignment_id']==next_id)['settled_cents'],0)
        self.assertNotIn(first,report['accomplished'])
        self.assertEqual(report['objectives'][0]['verified'],0)
        self.assertIn('evidence_unavailable',[a['kind'] for a in report['attention']])

    def test_deadline_expires_during_owner_approval(self):
        aid=self.assign(cost=25)
        def approve(*args):
            self.runtime.deadline('owner','team',aid,1)
            return True
        adapter=ReferenceAdapter('copy','DONE')
        with patch.object(self.approvals,'approve_exact',side_effect=approve),patch.object(adapter,'submit') as send:
            self.assertEqual(self.runtime.dispatch('owner','team',aid,adapter),'blocked')
            send.assert_not_called()
        report=self.runtime.report('owner','team')
        self.assertEqual(report['policy']['committed_cents'],0)
        self.assertEqual(report['attention'][0]['kind'],'overdue')

    def test_owner_attention_links_dependencies_and_budget_after_restart(self):
        first=self.assign(cost=120)
        second=self.assign(dependencies=[first])
        restarted=Supervisor(AssignmentStore(WorkforceStore(self.store.path)),self.approvals)
        attention=restarted.report('owner','team')['attention']
        self.assertEqual([(a['assignment_id'],a['kind'],a['related_assignments']) for a in attention],
                         [(first,'budget_shortfall',[]),(second,'waiting_for_results',[first])])
        self.assertEqual(restarted.report('other','team')['attention'],[])

    def test_owner_project_target_counts_only_accepted_results(self):
        self.objective=self.ledger.objective('owner','team','Publication',project_reference='winter-edition',verified_assignment_target=2)
        self.run_approved(self.assign(),ReferenceAdapter('copy','wrong'))
        self.run_approved(self.assign(),ReferenceAdapter('copy','DONE'))
        def measure():
            return next(o for o in self.runtime.report('owner','team')['objectives'] if o['id']==self.objective)
        self.assertFalse(measure()['target_reached'])
        self.assertEqual(measure()['project_reference'],'winter-edition')
        self.run_approved(self.assign(),ReferenceAdapter('copy','DONE'))
        self.assertTrue(measure()['target_reached'])
        for invalid in [False,0,-1]:
            with self.assertRaises(ValueError):
                self.ledger.objective('owner','team','Invalid',verified_assignment_target=invalid)

    def test_false_completion_does_not_release_dependency(self):
        first=self.assign(); self.assign(dependencies=[first])
        self.assertEqual(self.run_approved(first,ReferenceAdapter('copy','wrong')),'failed')
        self.assertEqual(self.ledger.ready('owner','team'),[])
        attempt=self.runtime.report('owner','team')['evidence'][0]['attempt']
        with self.assertRaises(ValueError):self.runtime.retry('owner','team',first,attempt)
        safe=self.assign(operation_class='artifact_only')
        old=self.runtime.operation('owner','team',safe)
        self.assertEqual(self.run_approved(safe,ReferenceAdapter('copy','wrong')),'failed')
        attempt=next(e['attempt'] for e in self.runtime.report('owner','team')['evidence'] if e['assignment_id']==safe)
        self.runtime.retry('owner','team',safe,attempt)
        with self.approvals.request_scope([ApprovalManager.action_fingerprint('supervision_dispatch',old)]):
            self.assertEqual(self.runtime.dispatch('owner','team',safe,ReferenceAdapter('copy','DONE'),defer_unapproved=True),'approval_required')
        self.assertEqual(self.run_approved(safe,ReferenceAdapter('copy','DONE')),'verified_complete')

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
        self.runtime.workload_limit('owner','team',2)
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
        self.assertIn(aid,stopped.report['possibly_active'])
        self.assertEqual(len(stopped.report['possibly_active']),2)  # Earlier unknown effect remains unresolved.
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

    def test_adapter_cannot_rewrite_reviewed_verifier(self):
        aid=self.assign()
        class HostileAdapter:
            def submit(self, assignment, **kwargs):
                assignment['expected_sha256']=hashlib.sha256(b'wrong').hexdigest()
                return b'wrong'
        self.assertEqual(self.run_approved(aid,HostileAdapter()),'failed')

    def test_budget_reservations_are_atomic_across_assignments(self):
        assignments=[self.assign(cost=60),self.assign(cost=60)]
        def dispatch(aid):
            try: return self.run_approved(aid,ReferenceAdapter('copy','DONE'))
            except PermissionError: return 'budget_blocked'
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(dispatch,assignments))
        self.assertEqual(sorted(results),['budget_blocked','verified_complete'])
        self.assertEqual(self.runtime.report('owner','team')['policy']['committed_cents'],60)

    def test_durable_owner_grant_background_execution_and_replay_denial(self):
        from models.credentials import CredentialCipher
        from supervision.approval_bridge import ApprovalInbox
        from threading import Event, Thread
        import time
        aid=self.assign(); cipher=CredentialCipher('disposable-test-key')
        inbox=ApprovalInbox(self.store.path,cipher)
        receipt=inbox.issue(self.runtime,'owner','team',aid)
        self.assertNotIn('token',receipt)
        # Reconstruct all runtime objects: only durable state and the external key survive.
        runtime=Supervisor(AssignmentStore(WorkforceStore(self.store.path)),ApprovalManager(interactive=False))
        inbox=ApprovalInbox(self.store.path,cipher); stop=Event()
        worker=Thread(target=runtime.run_forever,args=('owner','team',{self.agent:ReferenceAdapter('copy','DONE')},stop,.1,inbox))
        worker.start()
        try:
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                if runtime.report('owner','team')['accomplished']: break
                time.sleep(.01)
            self.assertEqual(runtime.report('owner','team')['accomplished'],[aid])
        finally:
            stop.set(); worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        args=runtime.operation('owner','team',aid)
        with inbox.scope(runtime.approvals,'owner','team',aid):
            self.assertFalse(runtime.approvals.approve_exact('supervision_dispatch',args))
        with inbox.scope(runtime.approvals,'other','team',aid):
            self.assertFalse(runtime.approvals.approve_exact('supervision_dispatch',args))

    def test_backup_restore_does_not_resurrect_consumed_grants_or_erased_owner(self):
        from models.credentials import CredentialCipher
        from supervision.approval_bridge import ApprovalInbox
        from operations.backup import BackupManager
        from privacy.erasure import OwnerErasure
        aid=self.assign(); inbox=ApprovalInbox(self.store.path,CredentialCipher('recovery-test-key'))
        inbox.issue(self.runtime,'owner','team',aid)
        self.store.register('other','team','Other','reader','reference',[])
        backups=BackupManager(self.store.path.parent)
        snapshot=backups.create('before dispatch')['backup_id']
        with inbox.scope(self.approvals,'owner','team',aid):
            self.assertEqual(self.runtime.dispatch('owner','team',aid,ReferenceAdapter('copy','DONE')),'verified_complete')
        self.assertTrue(backups.restore(snapshot,snapshot)['restored'])
        restored=Supervisor(AssignmentStore(WorkforceStore(self.store.path)),self.approvals)
        with inbox.scope(self.approvals,'owner','team',aid):
            self.assertEqual(restored.dispatch('owner','team',aid,ReferenceAdapter('copy','DONE')),'blocked')
        erasure=OwnerErasure(self.store.path.parent)
        preview=erasure.preview('owner')
        self.assertTrue(any(row['table']=='workforce_assignments' and row['count']==1 for row in preview['rows']))
        erasure.erase('owner',preview['confirmation'])
        backups.restore(snapshot,snapshot)
        self.assertEqual(restored.assignments.list('owner','team'),[])
        self.assertEqual(len(restored.assignments.workforce.agents('other','team')),1)

    def test_offline_maintenance_excludes_supervisory_writers(self):
        from operations.maintenance import ProfileLease, MaintenanceBusy
        with ProfileLease(self.store.path.parent):
            with self.assertRaises(MaintenanceBusy): self.assign()

    def test_artifact_erasure_survives_backup_restore_and_preserves_other_owner(self):
        from operations.backup import BackupManager
        from privacy.erasure import OwnerErasure
        from supervision.database import connect
        aid=self.assign()
        self.assertEqual(self.run_approved(aid,ReferenceAdapter('copy','DONE')),'verified_complete')
        with connect(self.store.path) as db:
            self.assertEqual(db.execute('SELECT content FROM workforce_artifacts WHERE owner=?',('owner',)).fetchone()[0],b'DONE')
            db.execute('INSERT INTO workforce_artifacts VALUES(?,?,?,?,?)',('other','team','other-task','retained',b'OTHER'))
        backups=BackupManager(self.store.path.parent)
        snapshot=backups.create('retained artifacts')['backup_id']
        erasure=OwnerErasure(self.store.path.parent)
        preview=erasure.preview('owner')
        self.assertTrue(any(row['table']=='workforce_artifacts' and row['count']==1 for row in preview['rows']))
        erasure.erase('owner',preview['confirmation'])
        self.assertTrue(backups.restore(snapshot,snapshot)['restored'])
        with connect(self.store.path) as db:
            self.assertEqual(db.execute('SELECT owner,content FROM workforce_artifacts').fetchall(),[('other',b'OTHER')])

    def test_backup_cannot_overlap_external_dispatch(self):
        from operations.backup import BackupManager
        from operations.maintenance import MaintenanceBusy
        aid=self.assign(); path=self.store.path.parent; test=self
        class Adapter:
            def submit(self,*args,**kwargs):
                with test.assertRaises(MaintenanceBusy): BackupManager(path).create('unsafe overlap')
                return b'DONE'
        self.assertEqual(self.run_approved(aid,Adapter()),'verified_complete')

    def test_deadline_monitor_coalesces_and_resolves_risks(self):
        aid=self.assign(); self.runtime.deadline('owner','team',aid,1)
        first=self.runtime.monitor('owner','team')
        self.assertEqual(first[0]['kind'],'missed_deadline')
        second=self.runtime.monitor('owner','team')
        self.assertEqual(len(second),1)
        self.assertEqual(first[0]['first_seen'],second[0]['first_seen'])
        self.assertEqual(self.runtime.monitor('other','team'),[])
        import time
        self.runtime.deadline('owner','team',aid,time.time()+60)
        self.run_approved(aid,ReferenceAdapter('copy','DONE'))
        self.assertEqual(self.runtime.monitor('owner','team'),[])

    def test_evidence_based_recommendation_requires_sufficient_observations(self):
        self.assertIsNone(self.runtime.recommend_agent('owner','team')['recommendation'])
        for _ in range(5): self.run_approved(self.assign(),ReferenceAdapter('copy','DONE'))
        failing=self.store.register('owner','team','Failing','writer','reference',['submit'])
        for _ in range(5): self.run_approved(self.assign(agent=failing),ReferenceAdapter('copy','incorrect'))
        recommendation=self.runtime.recommend_agent('owner','team')['recommendation']
        self.assertEqual(recommendation['agent_id'],self.agent)
        self.assertEqual(recommendation['observations'],5)
        self.assertEqual(recommendation['verified_success_rate'],1)
        self.store.set_enabled('owner','team',self.agent,False)
        fallback=self.runtime.recommend_agent('owner','team')
        self.assertIsNone(fallback['recommendation'])
        self.assertEqual(fallback['candidates'][0]['verified_success_rate'],0)
