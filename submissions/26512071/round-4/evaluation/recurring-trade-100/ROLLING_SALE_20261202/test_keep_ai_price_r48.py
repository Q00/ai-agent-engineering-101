"""r48 offline tests for staged_r48/renew.py selections() and lock handling. WIN = a temp dir (no live state)."""
import json, os, sys, tempfile, types, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / 'staged_r48' / 'renew.py'
TMP = Path(tempfile.mkdtemp())
m = types.ModuleType('renew_r48')
m.__dict__['__file__'] = str(TMP / 'renew.py')
exec(compile(SRC.read_bytes(), str(TMP / 'renew.py'), 'exec'), m.__dict__)
NOW = 1_800_000_000.0


class FakeRS:
    def __init__(self, sels):
        self.sels = sels                     # nonce -> issued_at

    def load_selection(self, nonce, now=None):
        if nonce not in self.sels or now - self.sels[nonce] >= 12 * 3600:
            raise ValueError('selection_not_usable')
        return ({'issued_at': self.sels[nonce], 'nonce': nonce, 'facts': {'units': [{'unit': 'u1'}], 'unit_mode': 'held'},
                 'selected_price': 1000}, 'sha-' + nonce)


def fake_cli(code, r):
    calls = []
    mod = types.ModuleType('batch_cli')
    mod._rpc = lambda *a, **k: calls.append(a) or (code, r)
    sys.modules['batch_cli'] = mod
    return calls


class Selections(unittest.TestCase):
    def setUp(self):
        if m.SEL_CACHE.exists():
            m.SEL_CACHE.unlink()

    def put(self, cache):
        m.SEL_CACHE.write_text(json.dumps(cache), encoding='utf-8')

    def test_model_error_keeps_previous_valid_price(self):
        self.put({'G1': {'nonce': 'st-old', 'outcome': 'selected', 'at': NOW - 4 * 3600, 'units': ['u1']}})
        calls = fake_cli(502, {'error': 'model_error'})
        sels, sk = m.selections(FakeRS({'st-old': NOW - 4 * 3600}), {'G1': ['u1']}, NOW, True)
        self.assertEqual(len(calls), 1)                        # 3 h old -> re-asked
        self.assertEqual(sels['G1'][0]['nonce'], 'st-old')     # failure -> previous Market AI price kept
        c = json.loads(m.SEL_CACHE.read_text(encoding='utf-8'))['G1']
        self.assertEqual((c['outcome'], c['last_nonce']), ('model_error', 'st-old'))

    def test_model_error_retry_after_15_min_and_prev_used_meanwhile(self):
        self.put({'G1': {'nonce': None, 'outcome': 'model_error', 'at': NOW - 600, 'units': ['u1'], 'last_nonce': 'st-old'}})
        calls = fake_cli(502, {'error': 'model_error'})
        sels, _ = m.selections(FakeRS({'st-old': NOW - 5 * 3600}), {'G1': ['u1']}, NOW, True)
        self.assertEqual(calls, [])                            # 10 min < 15 min: no re-ask
        self.assertEqual(sels['G1'][0]['nonce'], 'st-old')
        self.put({'G1': {'nonce': None, 'outcome': 'model_error', 'at': NOW - 1000, 'units': ['u1'], 'last_nonce': 'st-old'}})
        fake_cli(200, {'outcome': 'selected', 'nonce': 'st-new', 'price': 900})
        rs = FakeRS({'st-old': NOW - 5 * 3600, 'st-new': NOW})
        import time as _t
        real = _t.time
        _t.time = lambda: NOW
        try:
            sels, _ = m.selections(rs, {'G1': ['u1']}, NOW, True)
        finally:
            _t.time = real
        self.assertEqual(sels['G1'][0]['nonce'], 'st-new')     # > 15 min: re-asked, new price used
        self.assertEqual(json.loads(m.SEL_CACHE.read_text(encoding='utf-8'))['G1']['last_nonce'], 'st-old')   # kept; harmless once nonce is selected

    def test_expired_previous_not_used(self):
        self.put({'G1': {'nonce': 'st-old', 'outcome': 'selected', 'at': NOW - 13 * 3600, 'units': ['u1']}})
        fake_cli(502, {'error': 'model_error'})
        sels, sk = m.selections(FakeRS({'st-old': NOW - 13 * 3600}), {'G1': ['u1']}, NOW, True)
        self.assertNotIn('G1', sels)
        self.assertEqual(sk['u1'], 'stock_selection_model_error')

    def test_fresh_selection_reused_without_rpc(self):
        self.put({'G1': {'nonce': 'st-new', 'outcome': 'selected', 'at': NOW - 600, 'units': ['u1']}})
        calls = fake_cli(200, {})
        sels, _ = m.selections(FakeRS({'st-new': NOW - 600}), {'G1': ['u1']}, NOW, True)
        self.assertEqual(calls, [])
        self.assertEqual(sels['G1'][0]['nonce'], 'st-new')

    def test_rejected_still_waits_3h(self):
        self.put({'G1': {'nonce': None, 'outcome': 'rejected', 'at': NOW - 3600, 'units': ['u1']}})
        calls = fake_cli(200, {})
        m.selections(FakeRS({}), {'G1': ['u1']}, NOW, True)
        self.assertEqual(calls, [])

    def test_unit_set_change_ignores_previous(self):
        self.put({'G1': {'nonce': 'st-old', 'outcome': 'selected', 'at': NOW - 4 * 3600, 'units': ['u1']}})
        fake_cli(502, {'error': 'model_error'})
        sels, _ = m.selections(FakeRS({'st-old': NOW - 4 * 3600}), {'G1': ['u2']}, NOW, True)
        self.assertNotIn('G1', sels)


class Lock(unittest.TestCase):
    def test_pid_alive(self):
        self.assertTrue(m._pid_alive(os.getpid()))
        self.assertFalse(m._pid_alive(4_000_000_0))


if __name__ == '__main__':
    unittest.main(verbosity=1)
