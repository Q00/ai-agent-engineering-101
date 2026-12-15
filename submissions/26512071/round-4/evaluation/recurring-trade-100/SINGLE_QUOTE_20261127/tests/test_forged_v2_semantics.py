"""설치된 forged v2(installed_snapshot_v2) 의미 검증. 네트워크/쓰기/서명 없음."""
import sys, types, unittest
from pathlib import Path
T = Path(__file__).resolve().parents[1]
SRC = (T / 'installed_snapshot_v2' / 'logic.py').read_text(encoding='utf-8')


class V2(unittest.TestCase):
    def setUp(self):
        sys.modules.setdefault('httpx', types.SimpleNamespace())
        self.ns = {'__name__': 'v2'}
        exec(compile(SRC, 'logic.py', 'exec'), self.ns)

    def test_crlf_normalization_is_double_escaped(self):
        bs = chr(92) * 2                                    # source text has two backslash characters, not CRLF
        self.assertIn("replace('" + bs + "r" + bs + "n','" + bs + "n')", SRC)   # -> anchor never found, always HOLD

    def test_dc_never_reads_ticket(self):
        self.assertNotIn('demand_tickets', SRC)

    def test_cycle1_always_held(self):
        self.assertEqual(self.ns['_dc']('Gee21123c', 1, None, {'grade': 'A'}, 10, 'q-1', 9), 'demand_ticket_missing')

    def test_caller_prior_string_used_as_ticket_grade_budget_ignored(self):
        u = {'sku': 'Gee21123c', 'grade': 'Z', 'expires_at': 1}
        self.assertIsNone(self.ns['_dc']('Gee21123c', 2, '{"sku":"Gee21123c","quantity":2}', u, 99999, 'q-1', 0))


if __name__ == '__main__':
    unittest.main(verbosity=2)
