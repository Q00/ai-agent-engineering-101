"""One-shot correction of FORGE_REQUEST.txt: explicit kit.testing early-return line, <=1500 chars; pins unchanged."""
from pathlib import Path
p = Path(__file__).resolve().parents[1] / 'FORGE_REQUEST.txt'
s = p.read_bytes().decode('utf-8')
old = "test.py: assert run({},kit)['state']=='TEST_ONLY' (kit.testing early return; no file/network/pay).\n"
if old in s:
    s = s.replace(old, "run() line1, before any file/network: if kit.testing:return {'ok':True,'state':'TEST_ONLY','side_effects':[]}\n"
                       "test.py: assert run({},kit)['state']=='TEST_ONLY'\n")
    s = s.replace('Owner request, ONE forge only. ', 'Owner: ONE forge only. ', 1)
    s = s.replace('; no other forge, no retry/reforge, do not run/call it or safe_restock_100.',
                  '; no other forge/retry/reforge; do not run/call it or safe_restock_100.', 1)
    for a, b in (('First read_tool safe_restock_100 (v8). Then exactly one forge_tool, name demand_quote_guard_100',
                  'First read_tool safe_restock_100 (v8), then exactly one forge_tool demand_quote_guard_100'),
                 ('(quote/cost/stock/signed proof/unknown/fees/pay/confirm/currency)',
                  '(quote/cost/stock/proof/unknown/fees/pay/confirm)'),
                 ('run() line1, before any file/network:', 'run() line1 before any file/network:'),
                 ('exec them in their own namespace', 'exec them in own namespace'),
                 ('Owner: ONE forge only. ', 'ONE forge only. ')):
        assert s.count(a) == 1, a
        s = s.replace(a, b)
assert len(s) <= 1500, len(s)
p.write_bytes(s.encode('utf-8'))
print(len(s))
