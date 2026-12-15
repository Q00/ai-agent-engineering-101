"""r22: owner clearance floor = goods cost only (gas waived) for 책상/세척제/키친타올 걸이 until OWNER_CLEARANCE_UNTIL."""
import importlib.util, sqlite3, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE.parents[2].parents[2] / 'scripts' / 'round4'))          # maroo (fee table)


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / 'staged' / file)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


rs = load('rolling_select_staged_r22', 'rolling_select.py')
rl = load('rolling_staged_r22', 'rolling.py')
IN, OUT = rs.OWNER_CLEARANCE_UNTIL - 60, rs.OWNER_CLEARANCE_UNTIL + 60


def empty_root():
    r = Path(tempfile.mkdtemp()); (r / '.kit').mkdir()
    sqlite3.connect(r / rs.DB_REL).close()
    return r


class Clearance(unittest.TestCase):
    def test_same_policy_both_modules(self):
        self.assertEqual(rs.OWNER_CLEARANCE_SKUS, ('G02a83f63', 'G9cb0dff4', 'G0026722f'))
        self.assertEqual((rs.OWNER_CLEARANCE_SKUS, rs.OWNER_CLEARANCE_UNTIL), (rl.OWNER_CLEARANCE_SKUS, rl.OWNER_CLEARANCE_UNTIL))
        for m in (rs, rl):
            self.assertTrue(m.owner_goods_floor('G02a83f63', IN))
            self.assertFalse(m.owner_goods_floor('G02a83f63', OUT))
            self.assertFalse(m.owner_goods_floor('Ge4f2abc0', IN))     # kettle (real demand) not in clearance

    def test_stock_floor_goods_only(self):
        root = empty_root()
        f, b = rs.floor_for(root, {'sku': 'G0026722f', 'cost': 3190})
        self.assertEqual((f, b['kind']), (3190, 'owner_clearance_goods_only'))
        f, b = rs.floor_for(root, {'sku': 'Gfb75cab6', 'cost': 5591})
        self.assertEqual((f, b['kind']), (5591 + rs.GAS_FALLBACK, 'inventory_cost_plus_gas'))
        with self.assertRaises(ValueError):
            rs.floor_for(root, {'sku': 'G0026722f', 'cost': None})

    def test_min_price_never_below_goods(self):
        for goods in (3190, 5131, 22526):
            p = rs.min_price(goods)
            self.assertGreater(p - rs.fee(p), goods)
            self.assertLessEqual(p - 1 - rs.fee(p - 1), goods)

    def test_held_paths_patched(self):
        s = (HERE / 'staged' / 'rolling.py').read_text(encoding='utf-8')
        self.assertIn('floor = goods if owner_goods_floor(sku, now) else goods + gas', s)
        t = (HERE / 'staged' / 'rolling_select.py').read_text(encoding='utf-8')
        self.assertIn("'gas_credits_waived': gas", t)


if __name__ == '__main__':
    unittest.main(verbosity=2)
