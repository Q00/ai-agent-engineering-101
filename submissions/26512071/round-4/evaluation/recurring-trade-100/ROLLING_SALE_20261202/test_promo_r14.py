"""r14 staged promo.py: threaded replies, no '보증 없음', fixed feedback 'ask' post; plus the old test_promo suite run
against the STAGED module."""
import sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'staged'))
import promo                                          # noqa: E402  (staged copy)
assert Path(promo.__file__).resolve().parent == (HERE / 'staged').resolve()
sys.path.insert(1, str(HERE))
import test_promo as TP                               # noqa: E402  (reuses the staged module already imported)
from test_promo import *                              # noqa: E402,F401,F403  (old suite runs too)

NOW, Market, svc = TP.NOW, TP.Market, TP.svc


class PromoR14(unittest.TestCase):
    def setUp(self):
        Market.posts = []
        self.st = Path(tempfile.mkdtemp())

    def test_threaded_reply(self):
        code, _ = promo.post(svc(), {'kind': 'reply', 'target': '권순연-2249', 'sku': 'Gfb75cab6', 'thread': 77321},
                             state=self.st, now=NOW)
        self.assertEqual(code, 200)
        body = Market.posts[0][2]
        self.assertEqual(body['thread'], 77321)
        self.assertNotIn('보증 없음', body['text'])

    def test_unthreaded_reply_and_stock_have_thread_none_and_no_warranty_line(self):
        promo.post(svc(), {'kind': 'stock'}, state=self.st, now=NOW)
        self.assertIsNone(Market.posts[0][2]['thread'])
        self.assertNotIn('보증 없음', Market.posts[0][2]['text'])

    def test_bad_thread_rejected(self):
        for t in ('77321', 0, -1, True, 1.5):
            b = {'kind': 'reply', 'target': 'a', 'sku': 'Gfb75cab6', 'thread': t}
            self.assertEqual(promo.post(svc(), b, state=self.st, now=NOW)[0], 400, t)
        self.assertEqual(promo.post(svc(), {'kind': 'ask', 'thread': 5}, state=self.st, now=NOW)[0], 400)
        self.assertEqual(Market.posts, [])

    def test_ask_is_fixed_text(self):
        code, out = promo.post(svc(), {'kind': 'ask'}, state=self.st, now=NOW)
        self.assertEqual(code, 200)
        t = Market.posts[0][2]['text']
        self.assertTrue(t.startswith(promo.ASK_MARK)); self.assertIn('댓글', t); self.assertIn('크리넥스', t)
        self.assertIn('buy에 kimchyoungman', t)
        self.assertEqual(promo.post(svc(), {'kind': 'ask', 'text': 'x'}, state=Path(tempfile.mkdtemp()), now=NOW)[0], 400)


if __name__ == '__main__':
    unittest.main(verbosity=1)
