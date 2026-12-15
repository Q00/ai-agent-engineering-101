"""r22b: staged sale_service accepts floor == goods for the 3 clearance SKUs (in window), same constants as rolling."""
import re, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
def consts(f):
    s = (HERE / 'staged' / f).read_text(encoding='utf-8')
    return (re.search(r"^OWNER_CLEARANCE_SKUS = (.*)$", s, re.M).group(1),
            re.search(r"^OWNER_CLEARANCE_UNTIL = (\d+)$", s, re.M).group(1))
class R22b(unittest.TestCase):
    def test_same_constants(self):
        self.assertEqual(consts('sale_service.py'), consts('rolling_select.py'))
        self.assertEqual(consts('sale_service.py'), consts('rolling.py'))
    def test_check_only_waives_gas_for_clearance(self):
        s = (HERE / 'staged' / 'sale_service.py').read_text(encoding='utf-8')
        self.assertIn("0 if owner_goods_floor(o['sku']) else src['gas_credits']", s)
        self.assertNotIn("src['floor_credits'] == src['goods_credits'] + src['gas_credits'])", s)
if __name__ == '__main__': unittest.main(verbosity=2)
