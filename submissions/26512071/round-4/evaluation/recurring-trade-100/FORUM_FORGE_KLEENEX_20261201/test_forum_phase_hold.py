"""Forum phase over the ACTUAL candidate HOLD install (real Toolbox instance guards, real SDK forge + forge_runner
sandbox test, real sale phase). Disposable fixture Root/market/wallet; fake forum endpoint; never live."""
import json, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
sys.path[:0] = [str(HERE), str(SALE)]
import test_parent_hold_http as T          # noqa: E402
S, ss, chm, kit = T.S, T.ss, T.chm, T.agent_kit
import forum_forge_gate as g               # noqa: E402
import forum_phase as fph                  # noqa: E402

LOGIC = "import httpx, json\ndef run(args, kit):\n    if kit.testing:\n        return {'testing': True}\n    if args.get('probe_network'):\n        try:\n            httpx.get(kit.market + '/api/forum', timeout=5)\n            return {'network': 'reached'}\n        except Exception as e:\n            return {'network': 'blocked', 'why': str(e)[:120]}\n    open('forum_kleenex_state.json', 'w', encoding='utf-8').write(json.dumps({'text': args.get('text')}))\n    return {'wrote': True}\n"
TEST = "def test(run, kit):\n    assert run({}, kit) == {'testing': True}\n"


def forge_args(**kw):
    a = {'name': g.ALLOWED, 'description': 'fixture forum tool', 'permission': dict(g.EXPECTED_PERMISSION),
         'logic': LOGIC, 'test': TEST}
    a.update(kw)
    return a


class ForumPhaseHold(T.ParentHoldHTTP):
    test_actual_installer_http_native_signer_and_rollback = None
    test_actual_held_row_removes_card_and_prevents_signing = None
    test_missing_held_database_fails_closed = None
    test_missing_phase_authority_zero_sign = None
    test_phase_source_drift_zero_sign = None

    def forum_market(self):
        posts, m = [], self.market
        H = m.http.RequestHandlerClass

        def do_POST(h):
            n = int(h.headers.get('content-length') or 0); body = json.loads(h.rfile.read(n) or b'{}')
            ok = h.headers.get('authorization') == 'Bearer ' + m.token and h.path == '/api/forum'
            if ok:
                posts.append(body)
            data = json.dumps({'post': {'id': len(posts)}} if ok else {'error': 'unauthorized'}).encode()
            h.send_response(200 if ok else 401); h.send_header('content-length', str(len(data))); h.end_headers(); h.wfile.write(data)
        H.do_POST = do_POST
        return posts

    def test_forum_phase_one_forge_pinned_post_only_in_open_sale(self):
        rec = rt = None
        tmp = tempfile.TemporaryDirectory(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')
        try:
            rec, rt, box = self.begin_actual()
            (self.root / 'logs').mkdir(exist_ok=True)               # the actual Root has logs/ (SDK forge.jsonl)
            posts = self.forum_market()
            gate = g.Gate(g.test_config(tmp.name))
            funcs = {k: box.__dict__[k] for k in ('run', 'call', 'forge', 'handler')}
            self.assertTrue(chm.install_ready(self.root))
            # Without a registered phase every forum op stays denied.
            with self.assertRaises(chm.MaintenanceClosed):
                box.forge(forge_args())
            # Unverified phase object refused.
            class Fake: pass
            f = Fake(); f.box = box
            self.assertEqual(chm.register_forum_phase(box, f), ['forum_phase_unverified'])
            # Generation registration (allow_call False): exactly one gated forge through the original SDK forge.
            ph = fph.ForumPhase(box, chm, gate, allow_call=False)
            self.assertEqual(chm.register_forum_phase(box, ph), [])
            with self.assertRaises(chm.MaintenanceClosed):
                box.forge(forge_args(name='other_tool'))             # any other name: still HOLD-denied
            out = box.forge(forge_args())
            self.assertEqual(out.get('test'), 'passed', out)
            self.assertTrue((self.root / 'tools' / g.ALLOWED / 'forge.json').is_file())
            self.assertIn('already used', box.forge(forge_args()))
            self.assertEqual(box.call(g.ALLOWED, {'text': 'x'})['ok'], False)   # no posting in a forge registration
            chm.unregister_forum_phase(box)
            with self.assertRaises(chm.MaintenanceClosed):
                box.call(g.ALLOWED, {'text': 'x'})
            # Announce registration: needs Parent pin AND open sale phase.
            ph2 = fph.ForumPhase(box, chm, gate, allow_call=True)
            self.assertEqual(chm.register_forum_phase(box, ph2), [])
            self.assertIn('Parent', box.call(g.ALLOWED, {'text': 'x'})['error'])
            done = g.sha_file(gate.cfg.state / 'original' / 'completion.json')
            gate.cfg.run_acceptance.write_text(json.dumps({'accepted': True, 'marker': g.MARKER, 'tool': g.ALLOWED,
                'completion_sha256': done, 'logic_sha256': g.sha_file(self.root / 'tools' / g.ALLOWED / 'logic.py')}), encoding='utf-8')
            self.assertTrue(chm.sale_phase_open(box))
            r = self.run_tool(lambda: box.call(g.ALLOWED, {'text': 'fixture announce'}), self.clock)
            self.assertTrue(r.get('ok'), r); self.assertEqual(r['result'], {'wrote': True})
            self.assertEqual(json.loads((self.root / g.STATE_FILE).read_text(encoding='utf-8')), {'text': 'fixture announce'})
            n = self.run_tool(lambda: box.call(g.ALLOWED, {'probe_network': True}), self.clock)
            self.assertEqual(n['result']['network'], 'blocked', n)   # real sandbox: only market.ourolabs.ai
            self.assertEqual(posts, [])
            self.assertEqual(self.signs, [])                          # no wallet operation at all
            rt.close('fixture_close')                                 # sale window closed -> posting refused
            self.assertFalse(chm.sale_phase_open(box))
            self.assertIn('open sale window', box.call(g.ALLOWED, {'text': 'y'})['error'])
            self.assertEqual(posts, [])
            chm.unregister_forum_phase(box)
            self.assertTrue(chm.install_ready(self.root))
            self.assertTrue(all(box.__dict__[k] is fn for k, fn in funcs.items()))
        finally:
            if rt is not None:
                rt.close('cleanup')
            if rec is not None:
                chm._FORUM.clear(); chm._rollback(rec); chm._INSTALL = None
            tmp.cleanup()


if __name__ == '__main__':
    unittest.main()
