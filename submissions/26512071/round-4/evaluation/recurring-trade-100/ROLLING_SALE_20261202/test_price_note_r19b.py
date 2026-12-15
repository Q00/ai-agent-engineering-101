"""r19b: sales-turn facts say the price is at cost during the r18 window and why there is no warranty."""
import importlib.util, json, sys, types, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_converse_r15 as C                        # noqa: E402
ss = C.ss
_spec = importlib.util.spec_from_file_location('rolling_select_staged_r19b', HERE / 'staged' / 'rolling_select.py')
rs = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(rs)


def turn(now, fail=False):
    s, m = C.fake()
    s.clock = lambda: now
    if fail:
        m.complete = lambda *a, **k: (_ for _ in ()).throw(OSError('x'))
    out = ss.SaleRuntime._converse(s, {'text': '보증 있어요? 왜 이 가격이에요?', 'task_id': 't'})
    return out, m


class PriceNote(unittest.TestCase):
    def test_window_matches_rolling_select(self):
        src = (HERE / 'staged' / 'sale_service.py').read_text(encoding='utf-8')
        self.assertIn('TRAFFIC_UNTIL = %d' % rs.TRAFFIC_UNTIL, src)

    def test_in_window_facts(self):
        out, m = turn(rs.TRAFFIC_UNTIL - 60)
        f = C.facts_of(m)
        for o in f['offers']:
            self.assertTrue(o['price_note'].startswith('원가 수준 가격'))
            self.assertTrue(o['warranty'].startswith('없음(소량 재판매'))
            self.assertIn('expires_kst', o)                       # r15 facts kept
        self.assertIn('price_note', m.seen[1]['content'].split('FACTS_JSON:')[0])

    def test_after_window_no_note(self):
        out, m = turn(rs.TRAFFIC_UNTIL + 60)
        self.assertTrue(all('price_note' not in o for o in C.facts_of(m)['offers']))

    def test_fallback_line(self):
        out, _ = turn(rs.TRAFFIC_UNTIL - 60, fail=True)
        self.assertIn('지금은 원가 수준 가격', out['answer']['reply']); self.assertIn('살게요', out['answer']['reply'])
        out, _ = turn(rs.TRAFFIC_UNTIL + 60, fail=True)
        self.assertNotIn('원가', out['answer']['reply'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
