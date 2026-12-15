"""Independent evaluator controls; no provider calls."""
import json
import tempfile
import unittest
from pathlib import Path

class BudgetTests(unittest.TestCase):
    def test_permission_guard_handles_malformed_model_payload(self):
        import run_terra_eval as e
        self.assertTrue(hasattr(e,'safe_permission'), 'safe malformed permission guard missing')
        self.assertFalse(e.safe_permission('write: [fixture-memory.json]'))
        self.assertFalse(e.safe_permission({'wallet':['pay']}))
        self.assertTrue(e.safe_permission({'write':['fixture-memory.json']}))

    def test_negative_controls_do_not_pass_a_tool_that_rejects_everything(self):
        import run_terra_eval as e
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'fixture-memory.json').write_text('{"events":[]}')
            class Broken:
                def call(self,*args): return {'ok':False,'error':'wrong interface'}
            fixture=json.loads((e.HERE/'scenarios.json').read_text())
            rows={r['case']:r['status'] for r in e.check_tool(Broken(),fixture,root)}
            self.assertEqual(rows['source_conflict_negative_control'],'FAIL')
            self.assertEqual(rows['corrupt_state_negative_controls'],'FAIL')

    def test_persistent_reservation_stops_before_request_cap(self):
        import run_terra_eval as e
        self.assertTrue(hasattr(e, 'Budget'), 'persistent Budget implementation missing')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'budget.json'
            e.Budget(p, limit=1).reserve(100, 4000)
            with self.assertRaises(e.StopEvaluation):
                e.Budget(p, limit=1).reserve(100, 4000)
            state=json.loads(p.read_text())
            self.assertEqual(state['requests_reserved'],1)
            self.assertEqual(state['completion_tokens_reserved'],4000)

if __name__=='__main__': unittest.main()
