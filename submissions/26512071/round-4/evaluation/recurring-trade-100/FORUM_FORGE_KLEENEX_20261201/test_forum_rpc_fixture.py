"""forum_rpc over the ACTUAL candidate HOLD install + real SDK forge/forge_runner + real sale phase, with a FAKE Model that
returns a forge_tool move carrying the fixture stand-in tool. Plus the stand-in's posting logic run in-process against a
fake forum (the real sandbox only admits market.ourolabs.ai). Disposable fixture only; never live."""
import json, os, sys, tempfile, threading, time, types, unittest
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_forum_phase_hold as P          # noqa: E402  (actual-install fixture base)
T, S, ss, chm, kit, g = P.T, P.S, P.ss, P.chm, P.kit, P.g
import forum_rpc                           # noqa: E402
import fixture_standin_tool as stand       # noqa: E402


class FakeModel:
    def __init__(self, reply):
        self.reply, self.calls, self.seen = reply, 0, None

    def complete(self, messages, max_tokens=4000, timeout=180):
        self.calls += 1; self.seen = messages
        return self.reply


def move(**kw):
    a = {'name': g.ALLOWED, 'description': '판매 창 포럼 안내', 'permission': dict(g.EXPECTED_PERMISSION),
         'logic': stand.LOGIC, 'test': stand.TEST}
    a.update(kw)
    return json.dumps({'thought': 'forge the requested tool', 'action': 'forge_tool', 'args': a}, ensure_ascii=False)


class Forum:
    def __init__(self, token):
        self.posts, self.token, f = [], token, self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def _send(self, code, obj):
                d = json.dumps(obj, ensure_ascii=False).encode(); self.send_response(code)
                self.send_header('content-length', str(len(d))); self.end_headers(); self.wfile.write(d)

            def do_GET(self):
                if self.path.startswith('/api/forum'):
                    q = dict(x.split('=') for x in self.path.split('?', 1)[1].split('&')) if '?' in self.path else {}
                    since = int(q.get('since', 0))
                    return self._send(200, [p for p in f.posts if p['id'] > since][:100])
                if self.path == '/api/catalog':
                    return self._send(200, [{'sku': S.SKU, 'name': '크리넥스 35m 24롤'}])
                if self.path == '/api/inventory':
                    ok = self.headers.get('authorization') == 'Bearer ' + f.token
                    return self._send(200 if ok else 401, {'units': [{'unit': S.UNIT, 'sku': S.SKU, 'grade': 'C'}]} if ok else {})

            def do_POST(self):
                n = int(self.headers.get('content-length') or 0); b = json.loads(self.rfile.read(n))
                if self.headers.get('authorization') != 'Bearer ' + f.token:
                    return self._send(401, {})
                f.posts.append({'id': len(f.posts) + 100, 'text': b['text'], 'owner': 'kimchyoungman', 'role': 'shop'})
                return self._send(200, {'post': {'id': f.posts[-1]['id']}})
        self.http = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.url = 'http://127.0.0.1:%d' % self.http.server_port
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


class RpcFixture(P.ForumPhaseHold):
    test_forum_phase_one_forge_pinned_post_only_in_open_sale = None

    def svc(self, box, model, tmp):
        return types.SimpleNamespace(kit=kit, model=model, box=box, forum_fixture={
            'hold': chm, 'gate_config': g.test_config(tmp), 'state': Path(tmp) / 'rpc_state'})

    def test_rpc_forge_once_then_announce_only_with_pin_and_open_sale(self):
        rec = rt = None
        tmp = tempfile.TemporaryDirectory(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')
        try:
            rec, rt, box = self.begin_actual(); (self.root / 'logs').mkdir(exist_ok=True)
            # Wrong move from the model: rejected, no forge, intent consumed (no retry).
            bad = FakeModel(json.dumps({'action': 'reply', 'args': {}}))
            code, out = forum_rpc.forge(self.svc(box, bad, tmp.name))
            self.assertEqual((code, out['error']), (422, 'reply_not_forge_of_allowed_tool'))
            self.assertEqual(forum_rpc.forge(self.svc(box, bad, tmp.name))[1]['error'], 'generation_already_attempted')
            self.assertEqual(bad.calls, 1)
            self.assertIsNone(chm._forum_for(box))
        finally:
            if rt is not None:
                rt.close('cleanup')
            if rec is not None:
                chm._FORUM.clear(); chm._rollback(rec); chm._INSTALL = None
            tmp.cleanup()

    def test_rpc_positive_path(self):
        rec = rt = None
        tmp = tempfile.TemporaryDirectory(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')
        try:
            rec, rt, box = self.begin_actual(); (self.root / 'logs').mkdir(exist_ok=True)
            funcs = {k: box.__dict__[k] for k in ('run', 'call', 'forge', 'handler')}
            m = FakeModel(move())
            code, out = forum_rpc.forge(self.svc(box, m, tmp.name))
            self.assertEqual((code, out['outcome'], out['gate']), (200, 'forged', {'original': 'COMPLETED'}), out)
            sysmsg = m.seen[0]['content']; self.assertEqual(sysmsg, kit.WORLD + '\n\n' + kit.FORMAT)
            self.assertEqual(m.seen[1]['content'], forum_rpc.BRIEF.read_text(encoding='utf-8'))
            self.assertIsNone(chm._forum_for(box))                             # unregistered after the op
            self.assertTrue((self.root / 'tools' / g.ALLOWED / 'forge.json').is_file())
            # Announce: no pin -> refused by gate inside the tool call.
            code, out = forum_rpc.announce(self.svc(box, m, tmp.name))
            self.assertEqual(code, 422); self.assertIn('Parent', out['error'])
            gate = g.Gate(g.test_config(tmp.name))
            gate.cfg.run_acceptance.write_text(json.dumps({'accepted': True, 'marker': g.MARKER, 'tool': g.ALLOWED,
                'completion_sha256': g.sha_file(gate.cfg.state / 'original' / 'completion.json'),
                'logic_sha256': g.sha_file(self.root / 'tools' / g.ALLOWED / 'logic.py')}), encoding='utf-8')
            code, out = self.run_tool(lambda: forum_rpc.announce(self.svc(box, m, tmp.name)), self.clock)
            # Reached the tool in the real sandbox; the fixture market host (127.0.0.1) is outside market.ourolabs.ai.
            self.assertEqual(code, 422, out); self.assertIn('network', str(out['error']))
            self.assertEqual(self.signs, [])
            rt.close('closed')
            code, out = forum_rpc.announce(self.svc(box, m, tmp.name))
            self.assertEqual((code, out['error']), (409, 'sale_window_closed'))
            self.assertTrue(chm.install_ready(self.root)); self.assertTrue(all(box.__dict__[k] is fn for k, fn in funcs.items()))
        finally:
            if rt is not None:
                rt.close('cleanup')
            if rec is not None:
                chm._FORUM.clear(); chm._rollback(rec); chm._INSTALL = None
            tmp.cleanup()


class StandInLogic(unittest.TestCase):
    """The brief is implementable: post once per activation, read back, refuse wrong unit / closing window."""
    def test_post_once_readback_and_refusals(self):
        f = Forum('tok'); ns = {}
        exec(compile(stand.LOGIC, 'standin', 'exec'), ns)
        with tempfile.TemporaryDirectory(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch') as d:
            cwd = os.getcwd(); os.chdir(d)
            try:
                k = types.SimpleNamespace(testing=False, market=f.url, name='kimchyoungman', token=lambda r: 'tok')
                a = {'sku': S.SKU, 'unit': S.UNIT, 'grade': 'C', 'price': 15239, 'shop_url': 'https://shop.invalid',
                     'activation_id': 'act-1', 'not_after': time.time() + 600}
                r = ns['run'](a, k)
                self.assertEqual((r['status'], r['readback']), ('confirmed', True), r)
                self.assertEqual(len(f.posts), 1); t = f.posts[0]['text']
                for s in ('크리넥스 35m 24롤', '등급 C', '15239 credits', '보증 없음', 'https://shop.invalid', 'KST'):
                    self.assertIn(s, t)
                self.assertEqual(ns['run'](a, k)['status'], 'already_posted'); self.assertEqual(len(f.posts), 1)
                self.assertEqual(ns['run'](dict(a, activation_id='act-2', unit='u-other'), k)['reason'], 'inventory')
                self.assertEqual(ns['run'](dict(a, activation_id='act-3', not_after=time.time() + 10), k)['reason'], 'window_closing')
                self.assertEqual(len(f.posts), 1)
                self.assertEqual(ns['run'](a, types.SimpleNamespace(testing=True)), {'testing': True})
            finally:
                os.chdir(cwd); f.http.shutdown()


if __name__ == '__main__':
    unittest.main()
