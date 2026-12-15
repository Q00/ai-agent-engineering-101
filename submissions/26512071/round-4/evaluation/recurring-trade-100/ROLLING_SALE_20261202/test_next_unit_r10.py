"""r10 (owner chat "등급별로 바꿔"): the selection covers only the unit the frozen issuer sells next (its own floor),
identically in staged rolling_select.facts and renew_r10.next_only."""
import importlib.util, sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_rolling_start as TR                     # noqa: E402  (installs the staged modules first)
rs = TR.rs
import sale_native as sn                            # noqa: E402

W = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
spec = importlib.util.spec_from_file_location('renew_r10', W / 'renew_r10.py')
rn = importlib.util.module_from_spec(spec); spec.loader.exec_module(rn)

INV = {'units': [{'unit': 'u-c', 'sku': 'G1', 'grade': 'C'}, {'unit': 'u-b', 'sku': 'G1', 'grade': 'B'},
                 {'unit': 'u-x', 'sku': 'G2', 'grade': 'A'}]}


class NextUnit(unittest.TestCase):
    def setUp(self):
        self.orig = sn.issuer_first_unit
        sn.issuer_first_unit = lambda root, inv, sku, shop, now: {'G1': 'u-c', 'G2': 'u-x'}.get(sku)

    def tearDown(self):
        sn.issuer_first_unit = self.orig

    def test_facts_side_keeps_next_unit(self):
        us = [u for u in INV['units'] if u['sku'] == 'G1']
        self.assertEqual([u['unit'] for u in rs.next_unit_only('r', INV, 'G1', us, 0)], ['u-c'])

    def test_unchanged_when_next_unit_not_among(self):
        us = [{'unit': 'u-b', 'sku': 'G1'}, {'unit': 'u-z', 'sku': 'G1'}]
        self.assertEqual(rs.next_unit_only('r', INV, 'G1', us, 0), us)
        self.assertEqual(rs.next_unit_only('r', INV, 'G2', [INV['units'][2]], 0), [INV['units'][2]])

    def test_renew_side_same_unit_sets(self):
        by = {'G1': ['u-c', 'u-b'], 'G2': ['u-x'], 'G3': ['u-q', 'u-r']}
        out = rn.next_only(by, INV, 0)
        self.assertEqual(out, {'G1': ['u-c'], 'G2': ['u-x'], 'G3': ['u-q', 'u-r']})
        for sku in ('G1', 'G2'):
            us = [u for u in INV['units'] if u['sku'] == sku]
            self.assertEqual(out[sku], [u['unit'] for u in rs.next_unit_only('r', INV, sku, us, 0)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
