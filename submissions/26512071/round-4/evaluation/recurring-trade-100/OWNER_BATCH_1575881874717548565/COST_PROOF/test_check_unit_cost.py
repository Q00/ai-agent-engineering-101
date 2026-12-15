import copy, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_unit_cost as c

SRC = c.load_sources()
U, S = 'u-dd53f4c44960', 'Ge7c7a1f6'


class T(unittest.TestCase):
    def test_real_sources_bind(self):
        r = c.check(SRC, U, S)
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['all_in_actual_wei'], '8757175000000000000')
        self.assertEqual(r['budget_total_wei'], '8927410000000000000')

    def test_bounds_value_1_does_not_change_or_forge(self):
        s = copy.deepcopy(SRC); s['bounds']['skus'][S]['all_in_cost_credits'] = 1
        r = c.check(s, U, S)
        self.assertEqual(r['all_in_actual_wei'], '8757175000000000000')
        self.assertFalse(r['bounds_comparison_only']['bounds_all_in_matches'])

    def test_bounds_alone_cannot_prove(self):
        s = copy.deepcopy(SRC); s['intents'] = []
        self.assertFalse(c.check(s, U, S)['ok'])

    def test_another_unit_rejected(self):
        self.assertFalse(c.check(SRC, 'u-e5500db82f4b', S)['ok'])
        s = copy.deepcopy(SRC); s['supplier']['result']['units'][0]['unit'] = 'u-000000000000'
        self.assertFalse(c.check(s, U, S)['ok'])

    def test_same_sku_other_tx_rejected(self):
        s = copy.deepcopy(SRC)
        s['supplier']['tx_hash'] = '0x58cf2813465a82b31ff886a593a06599d0bc310666521f15b342a3eb7823756e'
        self.assertFalse(c.check(s, U, S)['ok'])
        s = copy.deepcopy(SRC); s['readback']['transaction']['value'] = hex(1)
        self.assertFalse(c.check(s, U, S)['ok'])

    def test_other_quote_rejected(self):
        s = copy.deepcopy(SRC); s['supplier']['quote_id'] = 'q-0000000000000000'
        self.assertFalse(c.check(s, U, S)['ok'])

    def test_grade_not_rewritten(self):
        self.assertFalse(c.check(SRC, U, S, grade='B')['ok'])


if __name__ == '__main__':
    unittest.main()
