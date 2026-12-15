"""Activate the forum-engagement generation (copy of ai-led-design-claude/activate.py; own receipt folder).

Same launch as evaluation/public-recovery-claude/activate.py (GasGuardedSigner,
trusted-test signing denial, miniapp key gate, official kit run, recovered URL
behind the public DNS + connector-hostname gate). Added: assert the installed
Toolbox routes a2a to customer_desk and retires the legacy keyword handlers,
and record the desk/checkout source hashes. Receipt goes to this folder.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
NET = ROOT / 'evaluation/public-recovery-claude'
sys.path.insert(0, str(NET))
import transport

TUNNEL = json.loads((NET / 'tunnel.json').read_text(encoding='utf-8'))
URL = TUNNEL['public_url']
HOST = URL.split('//', 1)[1]
assert transport.connector(TUNNEL['metrics'])['hostname'] == HOST, 'connector hostname mismatch'
assert transport.doh_status(HOST)[0], 'public DNS does not resolve ' + HOST

sys.path.insert(0, str(ROOT))
import customer_desk
import market_runtime
import strategy_bootstrap
import forge_utf8_runtime

KIT = ROOT.parents[2] / 'scripts/round4'
sys.path.insert(0, str(KIT))
import agent_kit as kit
# Output-only protocol diagnosis: never repair or execute malformed model output.
_original_parse = kit.parse
def _record_parse(raw):
    parsed = _original_parse(raw)
    if parsed is None:
        import time as _parse_time
        _folder = ROOT / 'evaluation/market-pricing-claude'
        try:
            _folder.mkdir(exist_ok=True)
            (_folder / ('invalid-model-response-%d.json' % _parse_time.time_ns())).write_text(
                json.dumps({'at': _parse_time.time(), 'raw': raw}, ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass
    return parsed
kit.parse = _record_parse
assert Path(kit.__file__).resolve() == (KIT / 'agent_kit.py').resolve()
agent = json.loads((ROOT / 'agent.json').read_text(encoding='utf-8'))
market_runtime.describe(agent)
bootstrap = strategy_bootstrap.load(ROOT, agent)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


with market_runtime.installed(kit, bootstrap), forge_utf8_runtime.installed(kit):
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
    probe = object.__new__(kit.Toolbox)
    probe.tools = {n: {'perm': {'handles': ['a2a']}} for n in customer_desk.RETIRED}
    assert probe.handler('a2a') == customer_desk.NAME, 'a2a not routed to customer desk'
    assert all(not probe.call(n, {})['ok'] for n in customer_desk.RETIRED), 'legacy handler still callable'
    birth, _ = transport.process_birth(os.getpid())
    receipt = {'pid': os.getpid(), 'created': birth,
               'public_url': URL, 'tunnel_pid': TUNNEL['pid'], 'tunnel_birth': TUNNEL['birth'],
               'signer_class': kit.Signer.__qualname__, 'toolbox_class': kit.Toolbox.__qualname__,
               'a2a_handler': probe.handler('a2a'), 'retired': list(customer_desk.RETIRED), 'retired_maintenance': list(market_runtime.RETIRED_MAINTENANCE), 'forum_engagement_note_sha256': hashlib.sha256(market_runtime.FORUM_ENGAGEMENT_NOTE.encode()).hexdigest(),
               'checkout_tools': customer_desk.CHECKOUT_TOOLS,
               'test_scope_method': hasattr(kit.Signer, 'test_capabilities'),
               'test_denials': denied, 'no_wallet_in_denial_probe': True,
               'sha256': {str(p.relative_to(ROOT)) if ROOT in p.parents else str(p): sha(p)
                          for p in [ROOT/'customer_desk.py', ROOT/'market_runtime.py', ROOT/'gas_budget_guard.py',
                                    ROOT/'ops_memory.py', ROOT/'forge_utf8_runtime.py',
                                    ROOT/'tools/kimchi_customer_checkout/logic.py',
                                    ROOT/'tools/kimchi_customer_checkout/forge.json',
                                    KIT/'agent_kit.py', Path(__file__), NET/'transport.py']}}
    (OUT/'generation.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    if '--preview' in sys.argv:
        print(json.dumps({'preview': True, 'denials': len(denied), 'url': URL, 'a2a': receipt['a2a_handler'],
                          'signer': kit.Signer.__qualname__, 'toolbox': kit.Toolbox.__qualname__}))
        raise SystemExit(0)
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
    print('ACTIVATION forum engagement note + ai-led customer desk installed; recovered public tunnel; test signatures denied', flush=True)
    kit.main()
