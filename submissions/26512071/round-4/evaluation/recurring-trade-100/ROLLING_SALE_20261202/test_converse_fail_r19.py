"""r19: staged SaleRuntime._converse logs a failure reason code and re-asks which product on BUY without sku."""
import json, sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_converse_r15 as C                        # noqa: E402  (staged modules via test_rolling_start)
ss = C.ss


def run(reply, raw=None):
    s, m = C.fake(reply=reply or {})
    if raw is not None:
        m.complete = lambda *a, **k: raw
    out = ss.SaleRuntime._converse(s, {'text': '살게요', 'task_id': 't'})
    rec = json.loads((s.dir / 'CONVERSE_LOG.jsonl').read_text(encoding='utf-8').splitlines()[-1])
    return out, rec


class Fail(unittest.TestCase):
    def test_buy_without_sku_reasks(self):
        out, rec = run({'action': 'reply', 'args': {'text': '네', 'data': {'intent': 'BUY_THIS_UNIT'}}})
        self.assertEqual((rec['ok'], rec['fail']), (False, 'buy_without_sku'))
        self.assertFalse(out['buy'])
        r = out['answer']['reply']
        self.assertTrue(r.startswith('어느 상품을 사실지'))
        self.assertIn('6399크레딧', r); self.assertIn('14856크레딧', r)
        self.assertEqual(out['answer']['state'], 'input_required')

    def test_unknown_sku_reasks(self):
        out, rec = run({'action': 'reply', 'args': {'text': '네', 'data': {'intent': 'BUY_THIS_UNIT', 'sku': 'Gnope'}}})
        self.assertEqual(rec['fail'], 'buy_without_sku'); self.assertFalse(out['buy'])

    def test_codes(self):
        self.assertEqual(run({'action': 'say', 'args': {}})[1]['fail'], 'not_reply_move')
        self.assertEqual(run({'action': 'reply', 'args': {'text': 'x', 'data': {'intent': 'MAYBE'}}})[1]['fail'], 'bad_intent')
        self.assertEqual(run(None, raw='그냥 텍스트')[1]['fail'], 'not_json')

    def test_exception_code_and_fallback(self):
        s, m = C.fake()
        def boom(*a, **k):
            raise OSError('x')
        m.complete = boom
        out = ss.SaleRuntime._converse(s, {'text': '?', 'task_id': 't'})
        rec = json.loads((s.dir / 'CONVERSE_LOG.jsonl').read_text(encoding='utf-8').splitlines()[-1])
        self.assertEqual((rec['fail'], rec['error_class']), ('exception:OSError', 'OSError'))
        self.assertIn('살게요', out['answer']['reply'])            # generic fallback unchanged

    def test_success_has_no_fail_and_no_text_logged(self):
        out, rec = run({'action': 'reply', 'args': {'text': '비밀문구', 'data': {'intent': 'BUY_THIS_UNIT', 'sku': 'G02f9f99c'}}})
        self.assertTrue(out['buy']); self.assertNotIn('fail', rec)
        self.assertNotIn('비밀문구', json.dumps(rec, ensure_ascii=False))


if __name__ == '__main__':
    unittest.main(verbosity=2)
