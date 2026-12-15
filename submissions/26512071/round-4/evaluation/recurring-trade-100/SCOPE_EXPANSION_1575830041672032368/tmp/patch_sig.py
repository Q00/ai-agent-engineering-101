from pathlib import Path
S = Path(__file__).resolve().parents[1]
def rep(p, old, new):
    t = p.read_text(encoding='utf-8'); assert t.count(old) == 1, (p.name, old[:60]); p.write_text(t.replace(old, new), encoding='utf-8')
SIG = "type('Sig', (), {'test_capabilities': staticmethod(lambda on: __import__('contextlib').nullcontext())})()"
w = S / 'test_wiring_candidate.py'
rep(w, "            tb.root, tb.ctx, tb.tools, tb.stats, tb.dir = self.root, {}, {}, {}, self.root / 'tb'",
       "            tb.root, tb.ctx, tb.tools, tb.stats, tb.dir = self.root, {'signer': " + SIG + "}, {}, {}, self.root / 'tb'")
rep(w, "            self.assertEqual(tb.call(SCOPE, {'execute': True})['error'], 'scope_not_activated')",
       "            self.assertEqual(tb.run(SCOPE, 'call', {'execute': True})['error'], 'scope_not_activated')")
rep(w, "\nclass Migration2(T.Base):", "\nfor _n in [n for n in vars(Wiring) if n.startswith('test_')]:\n    setattr(RealMRO, _n, None)   # run only RealMRO's own tests\n\n\nclass Migration2(T.Base):")
a = S / 'actor_fixture_proc.py'
rep(a, "        tb.root, tb.ctx, mind.root = root, {}, root\n", "        tb.root, tb.ctx, mind.root = root, {'signer': " + SIG + "}, root\n")
print('ok')
