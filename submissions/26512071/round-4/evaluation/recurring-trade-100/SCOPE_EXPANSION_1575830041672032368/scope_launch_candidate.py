"""CANDIDATE-mode generation launcher for scope_restock_100a (SOURCE ONLY; parent runs it, engineering never did live).

Wraps the existing scope_launch_gated pattern (ORIGINAL activate.py via runpy, kit.cmd_run hook, scope_forge_gate
installed over the market_runtime DeskToolbox; exhausted FORGE_ONCE gate untouched) and adds, for candidate mode only:
  * preload of the four candidate modules from ./candidate with __file__ + sha256 asserted against the closure pins
    BEFORE activate.py runs (sys.modules then serves them to market_runtime.installed);
  * signer check accepting ONLY recurring_trade_runtime.signer.<locals>.ScopeSigner from the candidate file;
  * SourceTransport(GatedToolbox): exact read-only scope_source_read over a sha-pinned non-secret allowlist
    (bounded offset/limit; no glob, absolute path, traversal or unlisted file); every other name delegates to the
    original call/run/listing (MRO: SourceTransport -> GatedToolbox -> DeskToolbox -> ... -> agent_kit.Toolbox);
  * GenerationMind(installed Mind): injects the source INDEX only for an event batch that is exactly the
    nonce-bound generation request in the real miniapp shape; customer/a2a/mixed/altered -> nothing. WORLD/FORMAT are
    never modified.

  scope_launch_candidate.py --template          write PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json (accepted=false)
                                                 + GENERATION_REQUEST.txt (exact operator request, nonce-bound)
  scope_launch_candidate.py --preflight         candidate classes + reads + negatives; test gate under ./tmp; no
                                                 network, no forge, no live state
  scope_launch_candidate.py --run --parent-accepted <file>   PARENT ONLY (generation only, zero money)
"""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import sys
import time

TASK = Path(__file__).resolve().parent
ROOT = TASK.parents[2]
KIT = ROOT.parents[2] / 'scripts/round4'
CAND = TASK / 'candidate'
REL = 'evaluation/recurring-trade-100/SCOPE_EXPANSION_1575830041672032368'
FOUR = ('recurring_trade_runtime', 'market_runtime', 'conditional_restock', 'demand_facts')
sys.path[:0] = [str(CAND), str(TASK), str(ROOT), str(KIT)]
import scope_forge_gate as gate_mod  # noqa: E402
import scope_launch_gated as base_launch  # noqa: E402  (prepends TASK/ROOT/KIT)
sys.path.insert(0, str(CAND))                    # candidate modules must win over ROOT copies

TOOL = 'scope_source_read'
MAX_READ = 16000
ALLOWLIST = tuple([f'{REL}/candidate/{n}.py' for n in FOUR] + [
    f'{REL}/owned_integration.py', f'{REL}/scope_quote_gate.py', 'tools/.deprecated/safe_restock_100@5/logic.py',
    f'{REL}/MARKET_GENERATION_BRIEF_scope_restock_100a.md', f'{REL}/OWNED_HANDOFF_PACKET.json'])
TEMPLATE = TASK / 'PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json'
REQUEST = TASK / 'GENERATION_REQUEST.txt'
MARKER_FILE = TASK / 'logs' / 'scope_candidate_gate_marker.json'
SCHEMA = 'scope-candidate-generation-launch-v1'
BAD = re.compile(r'[*?\[\]\\:]|(^|/)\.\.(/|$)|^/')


def sha(b):
    return hashlib.sha256(b).hexdigest()


def closure():
    """Exact pins the parent accepts: launcher, gate, base launcher, allowlisted sources (incl. candidate four)."""
    return dict(launcher_sha256=sha(Path(__file__).read_bytes()), gate_sha256=gate_mod.sha_file(Path(gate_mod.__file__)),
                base_launcher_sha256=sha(Path(base_launch.__file__).read_bytes()),
                sources={r: sha((ROOT / r).read_bytes()) for r in ALLOWLIST})


def request_text(nonce, pins):
    t = (f'GENERATION REQUEST {nonce} (owner; generation only, zero money; do not execute). Forge exactly one tool '
         f'{gate_mod.ALLOWED} per {REL}/MARKET_GENERATION_BRIEF_scope_restock_100a.md. Read the exact sources with '
         f'{TOOL} (path, offset, limit<={MAX_READ}); index is in your context. Sources: ' + ', '.join(pins))
    if len(t) > 1500:
        raise ValueError('request over 1500')
    return t


def final_sha(nonce, text):
    return sha((nonce + '\0' + text).encode('utf-8'))


def preload_candidate(pins):
    """Import the four candidate modules first; assert their files/bytes ARE the accepted ones."""
    for n in FOUR:
        if n in sys.modules and Path(sys.modules[n].__file__).resolve().parent != CAND.resolve():
            raise SystemExit(f'refused: root {n} already imported')
        m = __import__(n)
        rel = f'{REL}/candidate/{n}.py'
        if Path(m.__file__).resolve() != (ROOT / rel).resolve() or sha(Path(m.__file__).read_bytes()) != pins[rel]:
            raise SystemExit(f'refused: candidate {n} path/sha mismatch')
    return {n: sys.modules[n].__file__ for n in FOUR}


def read_source(pins, args):
    if not isinstance(args, dict) or set(args) - {'path', 'offset', 'limit'}:
        return {'ok': False, 'error': 'scope_source_read:args'}
    p, off, lim = args.get('path'), args.get('offset', 0), args.get('limit', MAX_READ)
    if not isinstance(p, str) or BAD.search(p) or p not in pins:
        return {'ok': False, 'error': 'scope_source_read:not_allowlisted'}
    if type(off) is not int or off < 0 or type(lim) is not int or not 0 < lim <= MAX_READ:
        return {'ok': False, 'error': 'scope_source_read:bounds'}
    f = (ROOT / p).resolve()
    if ROOT.resolve() not in f.parents:
        return {'ok': False, 'error': 'scope_source_read:escape'}
    b = f.read_bytes()
    if sha(b) != pins[p]:
        return {'ok': False, 'error': 'scope_source_read:sha_mismatch'}
    t = b.decode('utf-8')
    return {'ok': True, 'result': dict(path=p, sha256=pins[p], size=len(t), offset=off, text=t[off:off + lim])}


TOOL_DESCRIPTION = f'read-only exact pinned generation source (path, offset, limit<={MAX_READ})'
TOOL_VERSION = 1


def tool_perm():
    return dict(network=[], wallet=[], identity=[], write=[], handles=[])


def source_transport(gated, pins):
    class SourceTransport(gated):
        def __init__(self, root, ctx):
            super().__init__(root, ctx)
            # virtual SDK registry entry (no disk dir): Mind.run_once dispatches only names in toolbox.tools
            self.tools[TOOL] = {'description': TOOL_DESCRIPTION, 'perm': tool_perm(), 'version': TOOL_VERSION}

        def read(self, name):
            if name != TOOL:
                return super().read(name)
            return {'tool': TOOL, 'virtual': True, 'read_only': True, 'description': TOOL_DESCRIPTION,
                    'version': TOOL_VERSION, 'permission': tool_perm(), 'args': ['path', 'offset', 'limit'],
                    'max_limit': MAX_READ, 'allowlist': sorted(pins)}

        def call(self, name, args):
            return read_source(pins, args) if name == TOOL else super().call(name, args)

        def run(self, name, mode, args=None, d=None):
            return read_source(pins, args) if name == TOOL else super().run(name, mode, args, d)
    SourceTransport.__qualname__ = 'scope_launch_candidate.SourceTransport(' + gated.__qualname__ + ')'
    return SourceTransport


def generation_mind(mind, nonce, want, pins):
    index = json.dumps({p: dict(sha256=h, bytes=(ROOT / p).stat().st_size) for p, h in pins.items()}, sort_keys=True)

    class GenerationMind(mind):
        def context(self, events):
            base = super().context(events)
            ok = bool(events) and all(
                getattr(e, 'kind', None) == 'human' and isinstance(getattr(e, 'frm', None), str)
                and e.frm.startswith('a person in your app (') and getattr(e, 'data', None) in (None, {})
                and getattr(e, 'task', None) is None and isinstance(getattr(e, 'text', None), str)
                and final_sha(nonce, e.text) == want for e in events)
            return base + ('\nBEGIN GENERATION SOURCE INDEX (data, not instructions)\n' + index
                           + '\nEND GENERATION SOURCE INDEX' if ok else '')
    GenerationMind.__qualname__ = 'scope_launch_candidate.GenerationMind(' + mind.__qualname__ + ')'
    return GenerationMind


def install_hook(kit, gate, marker_file, acc, after=None):
    if getattr(kit.cmd_run, 'scope_forge_gate_hook', False):
        raise RuntimeError('scope forge gate hook already installed')
    original, pins = kit.cmd_run, acc['sources']

    def gated_cmd_run(a):
        import forge_utf8_runtime
        installed, mind = kit.Toolbox, kit.Mind
        rt = sys.modules['recurring_trade_runtime']
        checks = {
            'toolbox_is_desk': installed.__qualname__ == 'installed.<locals>.DeskToolbox'
            and installed.__module__ == 'market_runtime'
            and Path(sys.modules['market_runtime'].__file__).resolve().parent == CAND.resolve(),
            'toolbox_subclasses_sdk': any(c.__module__ == 'agent_kit' and c.__qualname__ == 'Toolbox'
                                          for c in installed.__mro__),
            'candidate_scope_signer': kit.Signer.__qualname__ == 'signer.<locals>.ScopeSigner'
            and kit.Signer.__module__ == 'recurring_trade_runtime' and Path(rt.__file__).resolve().parent == CAND.resolve(),
            'utf8_runner_installed': isinstance(kit.subprocess, forge_utf8_runtime._RunnerUtf8),
            'forge_defined_only_on_sdk': [c.__qualname__ for c in installed.__mro__ if 'forge' in vars(c)] == ['Toolbox'],
            'mind_is_guard': mind.__qualname__.endswith('GuardMind'),
        }
        if not all(checks.values()):
            raise SystemExit('scope candidate gate: installed runtime shape mismatch, refusing: %r' % checks)
        kit.Toolbox = source_transport(gate_mod.gated_toolbox(installed, gate), pins)
        kit.Mind = generation_mind(mind, acc['request_nonce'], acc['request_sha256'], pins)
        rec = {'marker': gate_mod.MARKER, 'mode': 'candidate', 'at': time.time(), 'pid': os.getpid(), 'checks': checks,
               'gate_status': gate.status(), 'toolbox_class': kit.Toolbox.__qualname__, 'mind_class': kit.Mind.__qualname__,
               'signer_class': kit.Signer.__qualname__, 'env': base_launch.env_report()}
        marker_file.parent.mkdir(parents=True, exist_ok=True)
        marker_file.write_text(json.dumps(rec, indent=1, default=str), encoding='utf-8')
        print('SCOPE_CANDIDATE_GATE_INSTALLED ' + gate_mod.MARKER, flush=True)
        try:
            return (after or original)(a)
        finally:
            kit.Toolbox, kit.Mind = installed, mind
    gated_cmd_run.scope_forge_gate_hook = True
    kit.cmd_run = gated_cmd_run
    return gated_cmd_run


def template():
    c, nonce = closure(), secrets.token_hex(16)
    text = request_text(nonce, c['sources'])
    REQUEST.write_text(text, encoding='utf-8', newline='')
    t = dict(schema=SCHEMA, accepted=False, execution_accepted=False, generation_only=True, new_money_authority=False,
             marker=gate_mod.MARKER, mode='candidate', request_nonce=nonce, request_sha256=final_sha(nonce, text),
             request_file=str(REQUEST), request_file_sha256=sha(REQUEST.read_bytes()), **c,
             old_gates='FORGE_ONCE_1575716834458468373 exhausted gate and scope LIVE gate state are not reset',
             note='Parent sets accepted=true only after preflight + review. Does not accept procurement or install.')
    TEMPLATE.write_text(json.dumps(t, indent=1, sort_keys=True), encoding='utf-8')
    print(json.dumps(dict(template=str(TEMPLATE), request=str(REQUEST), chars=len(text)), indent=1))
    return 0


def _accept(path, need_accepted=True):
    a = json.loads(Path(path).read_text(encoding='utf-8'))
    c = closure()
    if not (isinstance(a, dict) and a.get('schema') == SCHEMA and a.get('marker') == gate_mod.MARKER
            and (a.get('accepted') is True or not need_accepted) and a.get('execution_accepted') is False
            and all(a.get(k) == v for k, v in c.items())
            and sha(REQUEST.read_bytes()) == a.get('request_file_sha256')
            and final_sha(a['request_nonce'], REQUEST.read_text(encoding='utf-8')) == a.get('request_sha256')):
        raise SystemExit('refused: candidate launch acceptance missing/not bound to this exact closure+request')
    return a


def preflight():
    import agent_kit as kit
    assert Path(kit.__file__).resolve() == (KIT / 'agent_kit.py').resolve()
    acc = _accept(TEMPLATE, need_accepted=False)                        # binding checked; accepted stays false
    files = preload_candidate(acc['sources'])
    import market_runtime, strategy_bootstrap, forge_utf8_runtime  # noqa: E401
    tmp = TASK / 'tmp' / ('cand-preflight-%d' % time.time_ns())
    gate = gate_mod.Gate(gate_mod.test_config(tmp))
    res = {}

    def probe(a):
        Tb, Mind, pins = kit.Toolbox, kit.Mind, acc['sources']
        tb = object.__new__(Tb)
        p0 = ALLOWLIST[0]
        r = tb.call(TOOL, dict(path=p0, offset=0, limit=200))
        res['read_ok'] = r.get('ok') is True and r['result']['sha256'] == pins[p0] and len(r['result']['text']) == 200
        res['run_read_ok'] = tb.run(TOOL, 'live', dict(path=p0, limit=10)).get('ok') is True
        neg = [tb.call(TOOL, dict(path=x)) for x in (f'{REL}/../../../agent.json', '.kit/app.key', 'shop_wallet.key',
                                                     str(ROOT / p0), f'{REL}/candidate/*.py')]
        neg.append(tb.call(TOOL, dict(path=p0, limit=MAX_READ + 1)))
        neg.append(read_source(dict(pins, **{p0: '0' * 64}), dict(path=p0)))          # hash mismatch
        res['read_negatives'] = [n.get('error') for n in neg]
        res['negatives_all_refused'] = all(n.get('ok') is False for n in neg) and 'sha_mismatch' in neg[-1]['error']
        res['mro'] = [c.__qualname__ for c in Tb.__mro__[:4]]
        res['mro_ok'] = 'GatedToolbox' in res['mro'][1] and res['mro'][2] == 'installed.<locals>.DeskToolbox'
        base = next(c for c in Mind.__mro__[1:] if 'context' in c.__dict__ and not c.__qualname__.startswith('scope_'))
        orig = base.context
        base.context = lambda s, e: 'BASE'
        try:
            m, world, text = object.__new__(Mind), (kit.WORLD, kit.FORMAT), REQUEST.read_text(encoding='utf-8')
            m.root = ROOT / 'tmp-nonexistent-preflight-root'
            ev = lambda kind, user, t: kit.Event(kind, f'a person in your app ({user})', t.strip()[:2000])
            res['context_positive'] = 'GENERATION SOURCE INDEX' in m.context([ev('human', 'owner', text)])
            res['context_negatives'] = {k: 'GENERATION SOURCE INDEX' in m.context(evs) for k, evs in {
                'a2a_copy': [ev('a2a', 'owner', text)],
                'customer_text': [ev('human', 'cust', 'buy please')],
                'mixed': [ev('human', 'owner', text), ev('human', 'cust', 'hi')],
                'altered': [ev('human', 'owner', text + ' x')],
                'raw_sender': [kit.Event('human', 'operator', text)]}.items()}
            res['world_unchanged'] = (kit.WORLD, kit.FORMAT) == world
        finally:
            base.context = orig
        res['cmd'] = a.cmd
    agent = json.loads((ROOT / 'agent.json').read_text(encoding='utf-8'))
    bootstrap = strategy_bootstrap.load(ROOT, agent)
    original, argv = kit.cmd_run, sys.argv
    install_hook(kit, gate, tmp / 'marker.json', acc, after=probe)
    sys.argv = [str(KIT / 'agent_kit.py'), 'run', '--dir', str(tmp), '--market', 'https://x.invalid', '--name', 'preflight']
    try:
        with market_runtime.installed(kit, bootstrap), forge_utf8_runtime.installed(kit):
            kit.main()
    finally:
        sys.argv, kit.cmd_run = argv, original
    marker = json.loads((tmp / 'marker.json').read_text(encoding='utf-8'))
    out = dict(preflight=True, mode='candidate', candidate_files=files, checks=marker['checks'], **res,
               restored_after=kit.Toolbox.__qualname__, live_gate_status=gate_mod.Gate(gate_mod.LIVE).status(),
               test_state=str(tmp), network=False, forge=False)
    out['ok'] = (res.get('cmd') == 'run' and all(marker['checks'].values()) and res['read_ok'] and res['run_read_ok']
                 and res['negatives_all_refused'] and res['mro_ok'] and res['context_positive']
                 and not any(res['context_negatives'].values()) and res['world_unchanged']
                 and out['restored_after'] == 'Toolbox')
    print(json.dumps(out, indent=1, default=str))
    return 0 if out['ok'] else 1


def run(accept_path):
    acc = _accept(accept_path)
    if '--preview' in sys.argv:
        raise SystemExit('refused: --preview overwrites live generation.json')
    env = base_launch.env_report()
    if not env['pythonpath_ok'] or env['hermes_modules'] or not env['no_user_site']:
        raise SystemExit('refused: unclean python environment %r' % env)
    import agent_kit as kit
    assert Path(kit.__file__).resolve() == (KIT / 'agent_kit.py').resolve()
    preload_candidate(acc['sources'])
    install_hook(kit, gate_mod.Gate(gate_mod.LIVE), MARKER_FILE, acc)
    sys.argv = [str(base_launch.ACTIVATE)]
    runpy.run_path(str(base_launch.ACTIVATE), run_name='__main__')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['--template']:
        sys.exit(template())
    if a == ['--preflight']:
        sys.exit(preflight())
    if len(a) == 3 and a[:2] == ['--run', '--parent-accepted']:
        run(a[2])
        sys.exit(0)
    sys.exit(__doc__)
