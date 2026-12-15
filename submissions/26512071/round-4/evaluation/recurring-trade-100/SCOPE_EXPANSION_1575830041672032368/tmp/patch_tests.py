from pathlib import Path
S = Path(__file__).resolve().parents[1]
w = S / 'test_wiring_candidate.py'
u = w.read_text(encoding='utf-8')
i = u.index('    def test_two_stage_review_decision_before_pay_one_admission(self):')
j = u.index('    def test_final_reply_without_nonce_never_decides_or_pays(self):')
new = (S / 'tmp' / 'new_tests.txt').read_text(encoding='utf-8')
u = u[:i] + new + u[j:]
u = u.replace("from types import SimpleNamespace\n", "import subprocess\nfrom types import SimpleNamespace\n")
old = """        self.assertEqual(df.scope_demand_obs(dem), [{'id': 'd2', 'src': 'a2a_handler', 'text': 'need G1'}])"""
new2 = """        self.assertEqual(df.scope_demand_obs(dem), [])                   # no ref -> never invented ids
        dem = json.dumps({'observations': [
            {'ref': 'm:1', 'src': 'ops_memory:operator', 'text': 'buy G1'},
            {'ref': 'm:2', 'src': 'ops_memory:a2a_handler', 'text': 'eyJabcdefghij.abcdefghijk'},
            {'ref': 'handler_in:z', 'src': 'ops_memory:a2a_handler', 'text': 'need G1'}]})
        self.assertEqual(df.scope_demand_obs(dem), [{'ref': 'handler_in:z', 'src': 'ops_memory:a2a_handler',
                                                     'text': 'need G1'}])
        self.assertRaises(ValueError, df.scope_context_packet, {}, cat, dem, 10)     # fail closed, no truncation"""
assert u.count(old) == 1
w.write_text(u.replace(old, new2), encoding='utf-8')
