"""Offline check of the ACTUAL MarketAI-generated tools/forum_kleenex_announce/logic.py against a fake forum (in-process,
temp cwd). Run before the Parent pin; never touches the live market."""
import os, sys, tempfile, time, types, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_forum_rpc_fixture as R   # noqa: E402  (Forum fake)
LOGIC = HERE.parents[2] / 'tools' / 'forum_kleenex_announce' / 'logic.py'


class Generated(unittest.TestCase):
    def test_generated_logic(self):
        f = R.Forum('tok'); ns = {}
        exec(compile(LOGIC.read_text(encoding='utf-8'), 'generated', 'exec'), ns)
        with tempfile.TemporaryDirectory(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch') as d:
            cwd = os.getcwd(); os.chdir(d)
            try:
                k = types.SimpleNamespace(testing=False, market=f.url, name='kimchyoungman', token=lambda r: 'tok')
                a = {'sku': R.S.SKU, 'unit': R.S.UNIT, 'grade': 'C', 'price': 15239, 'shop_url': 'https://shop.invalid',
                     'activation_id': 'act-1', 'not_after': time.time() + 600}
                r = ns['run'](a, k)
                self.assertEqual((r['status'], r['readback']), ('confirmed', True), r)
                self.assertEqual(len(f.posts), 1); t = f.posts[0]['text']; print(repr(t))
                for s in ('kimchyoungman', '크리넥스 35m 24롤', '등급 C', '15239 credits', '보증 없음', 'https://shop.invalid'):
                    self.assertIn(s, t)
                self.assertEqual(ns['run'](a, k)['status'], 'already_posted'); self.assertEqual(len(f.posts), 1)
                self.assertEqual(ns['run'](dict(a, activation_id='act-2', unit='u-other'), k)['reason'], 'inventory')
                self.assertEqual(ns['run'](dict(a, activation_id='act-3', not_after=time.time() + 10), k)['reason'], 'window_closing')
                self.assertEqual(ns['run'](dict(a, activation_id='act-4', grade='B'), k)['reason'], 'inventory')
                self.assertEqual(len(f.posts), 1)
                self.assertEqual(sorted(os.listdir(d)), ['forum_kleenex_state.json'])
                self.assertEqual(ns['run'](a, types.SimpleNamespace(testing=True)), {'testing': True})
            finally:
                os.chdir(cwd); f.http.shutdown()


if __name__ == '__main__':
    unittest.main()
