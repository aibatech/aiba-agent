import tempfile
import unittest
from pathlib import Path
from supervision.store import WorkforceStore
from supervision.assignments import AssignmentStore

class AssignmentTests(unittest.TestCase):
    def test_dependencies_isolation_and_false_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            workforce=WorkforceStore(Path(tmp)/'state.db'); ledger=AssignmentStore(workforce)
            agent=workforce.register('owner','team','Writer','writer','custom',['submit'])
            objective=ledger.objective('owner','team','Prepare campaign',1)
            first=ledger.assign('owner','team',objective,agent,'Research',['Cite sources'])
            second=ledger.assign('owner','team',objective,agent,'Draft',['Use research'],[first])
            self.assertEqual([a['id'] for a in ledger.ready('owner','team')],[first])
            ledger.submit('owner','team',first,agent,'unverified-artifact-reference')
            self.assertEqual(ledger.ready('owner','team'),[])
            restarted=AssignmentStore(WorkforceStore(workforce.path))
            self.assertEqual(next(a for a in restarted.list('owner','team') if a['id']==first)['status'],'submitted_for_review')
            self.assertEqual(restarted.list('other','team'),[])
            with self.assertRaises(ValueError): ledger.submit('owner','other',second,agent,'reference')
            with self.assertRaises(ValueError): ledger.assign('other','team',objective,agent,'Attack',['No'])
            with self.assertRaises(ValueError): ledger.assign('owner','team',objective,agent,'Cycle',['No'],['nonexistent'])
            with self.assertRaises(ValueError): ledger.submit('owner','team',first,agent,'duplicate')
            workforce.delete_scope('owner','team')
            self.assertEqual(ledger.list('owner','team'),[])

    def test_disabled_or_limited_agents_cannot_receive_assignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            workforce=WorkforceStore(Path(tmp)/'state.db'); ledger=AssignmentStore(workforce)
            agent=workforce.register('owner','team','Observer','observer','mcp',['health'])
            objective=ledger.objective('owner','team','Goal')
            with self.assertRaises(ValueError): ledger.assign('owner','team',objective,agent,'Do work',['Outcome'])
            capable=workforce.register('owner','team','Worker','worker','custom',['submit'])
            workforce.set_enabled('owner','team',capable,False)
            with self.assertRaises(ValueError): ledger.assign('owner','team',objective,capable,'Do work',['Outcome'])
