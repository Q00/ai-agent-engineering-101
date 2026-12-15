import io, sys, unittest
from contextlib import redirect_stdout
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent)]
import inventory_client as ic


class T(unittest.TestCase):
    def test_fixed_get_and_summary_only(self):
        seen = []
        ic.batch_cli._rpc = lambda *a, **k: (seen.append((a, k)), (200, {'ok': True, 'round': 3, 'unit_count': 1, 'units': [
            {'unit': 'u1', 'sku': 'S1', 'grade': 'A', 'expires_at': 9, 'cert_present': True,
             'cert': {'cert': {}, 'sig': 'RAWSIG'}}]}))[1]
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(ic.main(), 0)
        self.assertEqual(seen, [(('GET', 'inventory'), {})])
        self.assertIn('unit=u1 sku=S1 grade=A expires_at=9 cert_present=True', buf.getvalue())
        self.assertNotIn('RAWSIG', buf.getvalue())


if __name__ == '__main__':
    unittest.main()
