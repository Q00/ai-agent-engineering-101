"""설치된 forged v1(installed_snapshot)을 임시 root에서 실행해 계약 위반을 재현한다. 네트워크/서명 없음."""
import json, os, shutil, sys, tempfile, time, types, unittest
from pathlib import Path
T = Path(__file__).resolve().parents[1]
ROOT = T.parents[2]
SNAP = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else T / 'installed_snapshot'


class FakeKit:
    testing = False
    market = 'https://market.invalid'
    def __init__(self): self.paid = []
    def token(self, role): return 'tok'
    def pay(self, *a, **k): self.paid.append(a); return '0x' + 'a' * 64


class V1(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.cwd = os.getcwd(); os.chdir(self.d)
        (Path(self.d) / 'tools/.deprecated/safe_restock_100@5').mkdir(parents=True)
        shutil.copy(ROOT / 'tools/.deprecated/safe_restock_100@5/logic.py', Path(self.d) / 'tools/.deprecated/safe_restock_100@5/logic.py')
        self.calls = []
        fake = types.SimpleNamespace(get=lambda *a, **k: self.calls.append(('GET', a)), post=lambda *a, **k: self.calls.append(('POST', a)))
        self.ns = {'__name__': 'logic'}
        sys.modules['httpx'] = fake
        exec(compile((SNAP / 'logic.py').read_text(encoding='utf-8'), 'logic.py', 'exec'), self.ns)
    def tearDown(self):
        os.chdir(self.cwd); shutil.rmtree(self.d, ignore_errors=True); sys.modules.pop('httpx', None)
    def ticket(self, mandate):
        now = int(time.time()); p = Path(self.d) / 'evaluation/recurring-trade-100/demand_tickets'; p.mkdir(parents=True)
        (p / 'current.json').write_text(json.dumps({'schema': 'demand-ticket-v1', 'mandate_id': mandate, 'cycle_id': 'Gee21123c.c1', 'sku': 'Gee21123c', 'prior_settlement': None, 'grade': 'A', 'max_credits': 50, 'min_life_s': 0, 'issued_at': now, 'not_after': now + 60}))
    def test_caller_dict_trusted_no_official_quote(self):
        """v1 검증 대상이 공식 quote가 아니라 caller args의 unit/total/quote_id. 공식 POST /api/supply 0회."""
        self.ticket(self.ns['MANDATE'])
        k = FakeKit(); now = int(time.time())
        r = self.ns['run']({'sku': 'Gee21123c', 'mandate_id': self.ns['MANDATE'], 'max_tokrw': 100, 'go': True, 'unit': {'grade': 'A', 'expires_at': now + 999, 'unit': 'FORGED'}, 'total': 1, 'quote_id': 'caller-forged', 'deadline': now + 60}, k)
        rec = json.loads((Path(self.d) / 'restock_records/demand_validation_Gee21123c.c1.json').read_text())
        print('V1_RESULT', json.dumps(r), 'RECORD', json.dumps(rec), 'HTTP_CALLS', len(self.calls), 'PAID', len(k.paid))
        self.assertEqual(r['status'], 'VALIDATED'); self.assertEqual(rec['quote_id'], 'caller-forged'); self.assertEqual(self.calls, []); self.assertEqual(k.paid, [])
    def test_wrong_mandate_literal(self):
        self.assertNotEqual(self.ns['MANDATE'], 'recurring-procurement-100-v1')
    def test_never_execs_archive(self):
        src = (SNAP / 'logic.py').read_text(encoding='utf-8')
        self.assertNotIn('exec(', src); self.assertNotIn('kit.pay', src); self.assertNotIn('/api/supply', src)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0], '-v'])
