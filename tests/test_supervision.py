import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from supervision.store import WorkforceStore
from supervision.adapters import poll_health

class SupervisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'workforce.db'; self.store = WorkforceStore(self.path)
        self.agent = self.store.register('alice','business','Research','research','custom',['health'])

    def test_restart_isolation_and_unknown_visibility(self):
        other = WorkforceStore(self.path)
        self.assertEqual(other.agents('alice','business')[0]['id'], self.agent)
        self.assertEqual(other.agents('bob','business'), [])
        self.assertEqual(other.agents('alice','personal'), [])
        self.assertEqual(other.briefing('alice','business')['agents'][0]['health'], 'unknown')
        with self.assertRaises(KeyError): other.set_enabled('bob','business',self.agent,False)

    def test_reported_health_is_not_independent_evidence(self):
        self.store.observe('alice','business',self.agent,1,'reported',True)
        report = self.store.briefing('alice','business')
        self.assertEqual(report['agents'][0]['health'],'unknown')
        self.assertEqual(report['recent_evidence'][0]['source'],'agent_reported')

    def test_duplicate_events_concurrent_and_stale(self):
        def record(_): return self.store.observe('alice','business',self.agent,1,'same',True,'independently_observed')
        with ThreadPoolExecutor(max_workers=6) as pool:
            self.assertEqual(sum(pool.map(record,range(12))),1)
        with patch('supervision.store.time.time',return_value=10**12):
            self.assertEqual(self.store.briefing('alice','business')['agents'][0]['health'],'stale')

    def test_disable_fences_inflight_adapter(self):
        store=self.store; aid=self.agent
        class Adapter:
            def check_health(self, *, timeout_seconds):
                store.set_enabled('alice','business',aid,False)
                store.set_enabled('alice','business',aid,True)
                return True
        with self.assertRaises(PermissionError): poll_health(store,'alice','business',aid,Adapter(),'late')
        self.assertEqual(store.briefing('alice','business')['recent_evidence'],[])

    def test_adapter_failure_redacts_and_unsupported_is_explicit(self):
        class Adapter:
            def check_health(self, *, timeout_seconds): raise RuntimeError('synthetic-private-value')
        poll_health(self.store,'alice','business',self.agent,Adapter(),'failed')
        report=self.store.briefing('alice','business')
        self.assertEqual(report['agents'][0]['health'],'unavailable')
        self.assertNotIn('synthetic-private-value',json.dumps(report))
        aid=self.store.register('alice','business','Limited','review','mcp',[])
        with self.assertRaises(ValueError): poll_health(self.store,'alice','business',aid,Adapter(),'unsupported')

    def test_scoped_deletion_preserves_other_owner(self):
        self.store.register('bob','business','Bob','review','custom',[])
        self.store.observe('alice','business',self.agent,1,'one',True)
        self.store.delete_scope('alice','business')
        self.assertEqual(self.store.briefing('alice','business')['recent_evidence'],[])
        self.assertEqual(self.store.agents('alice','business'),[])
        self.assertEqual(len(self.store.agents('bob','business')),1)

    def test_real_cli_process_restart(self):
        args=[sys.executable,'-m','supervision','--database',str(self.path),'--owner','cli-owner','--workspace','team']
        registered=json.loads(subprocess.check_output(args+['register','--name','Writer','--role','writing','--integration','custom'],text=True))
        report=json.loads(subprocess.check_output(args+['briefing'],text=True))
        self.assertEqual(report['agents'][0]['id'],registered['agent_id'])
        self.assertEqual(report['agents'][0]['health'],'unknown')
