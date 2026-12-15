"""Owned transport-only launch after quick-tunnel DNS loss; no business edits.

Same generation as test-isolation-activation-20261125T114445/activate.py
(GasGuardedSigner, trusted-test signing denial, miniapp key gate, official kit
run) except the public URL now comes from tunnel.json and must pass a public
DNS + connector-hostname gate before the shop joins the market with it.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(OUT))
import transport

TUNNEL = json.loads((OUT / 'tunnel.json').read_text(encoding='utf-8'))
URL = TUNNEL['public_url']
HOST = URL.split('//', 1)[1]
# Never register a hostname the public cannot resolve or our connector does not own.
assert transport.connector(TUNNEL['metrics'])['hostname'] == HOST, 'connector hostname mismatch'
assert transport.doh_status(HOST)[0], 'public DNS does not resolve ' + HOST

sys.path.insert(0, str(ROOT))
import market_runtime
import strategy_bootstrap
import forge_utf8_runtime

KIT = ROOT.parents[2] / 'scripts/round4'
sys.path.insert(0, str(KIT))
import agent_kit as kit
assert Path(kit.__file__).resolve() == (KIT / 'agent_kit.py').resolve()
agent = json.loads((ROOT / 'agent.json').read_text(encoding='utf-8'))
market_runtime.describe(agent)
bootstrap = strategy_bootstrap.load(ROOT, agent)

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

with market_runtime.installed(kit, bootstrap), forge_utf8_runtime.installed(kit):
    # Exercise the exact installed class without constructing a signer, wallet,
    # server or real capability. Trusted test metadata must reject before keys.
    inert = object.__new__(kit.Signer)
    inert.caps = {'inert-only': {'trusted_test': True}}
    denied = []
    for flag in (False, True):
        for op in ('sign', 'sign_jwt'):
            try:
                inert.do({'cap': 'inert-only', 'op': op, 'testing': flag,
                          'trusted_test': False, 'role': 'shop', 'obj': {}, 'payload': {}})
            except PermissionError:
                denied.append({'op': op, 'testing': flag, 'denied': True})
            else:
                raise AssertionError('trusted test signature was not denied')
    birth, _ = transport.process_birth(os.getpid())
    receipt = {'pid': os.getpid(), 'created': birth,
               'public_url': URL, 'tunnel_pid': TUNNEL['pid'], 'tunnel_birth': TUNNEL['birth'],
               'signer_class': kit.Signer.__qualname__,
               'toolbox_class': kit.Toolbox.__qualname__,
               'test_scope_method': hasattr(kit.Signer, 'test_capabilities'),
               'test_denials': denied, 'no_wallet_in_denial_probe': True,
               'sha256': {str(p.relative_to(ROOT)) if ROOT in p.parents else str(p): sha(p)
                          for p in [ROOT/'market_runtime.py', ROOT/'gas_budget_guard.py',
                                    ROOT/'forge_utf8_runtime.py', KIT/'agent_kit.py', Path(__file__),
                                    OUT/'transport.py']}}
    (OUT/'generation.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    if '--preview' in sys.argv:
        print(json.dumps({'preview': True, 'denials': len(denied), 'url': URL,
                          'signer': kit.Signer.__qualname__, 'toolbox': kit.Toolbox.__qualname__}))
        raise SystemExit(0)
    # Preserve original miniapp gate, as the existing app tunnel remains live.
    import miniapp
    original_app = miniapp.app
    def secured_app(root, *args, **kwargs):
        kwargs['key'] = miniapp.access_key(root)
        return original_app(root, *args, **kwargs)
    miniapp.app = secured_app
    source = Path('C:/Users/qkrgk/agent-market/rejoin.ps1').read_text(encoding='utf-8-sig')
    match = re.search(r'\x24env:MARKET_OWNER\s*=\s*\x22([^\x22]+)\x22', source)
    assert match and match.group(1)
    assert (ROOT/'shop_wallet.key').is_file() and (ROOT/'buyer_wallet.key').is_file()
    sys.argv = [str(KIT/'agent_kit.py'), 'run', '--dir', str(ROOT),
                '--market', 'https://market.ourolabs.ai', '--name', 'kimchyoungman',
                '--owner', match.group(1), '--public-url', URL,
                '--port', '18940', '--app', '18840']
    print('ACTIVATION generation installed; recovered public tunnel; test signatures denied', flush=True)
    kit.main()
