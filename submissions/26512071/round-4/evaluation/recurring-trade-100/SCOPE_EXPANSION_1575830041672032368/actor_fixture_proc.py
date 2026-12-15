"""FIXTURE actor process for the process-boundary test: a SEPARATE python process that loads the candidate modules
and the ACTUAL market_runtime.installed() DeskToolbox/GuardMind classes, and sees the CLI review only through the
shared fixture root (bridge/lease files + DB). Executor = spy (records to <root>/actor_calls.jsonl). Fixture only:
no HTTP, no official tool, no money. stdin JSON {root, init_id, record_sha256, new_sha, clock, ops:[...]}."""
import json
from pathlib import Path
import sys

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[2]
sys.path[:0] = [str(STAGE / 'candidate'), str(STAGE), str(ROOT), str(ROOT.parents[2] / 'scripts/round4')]
from unittest.mock import patch  # noqa: E402
import agent_kit as kit  # noqa: E402
import recurring_trade_runtime as rt  # noqa: E402
import market_runtime as mr  # noqa: E402
import owned_integration as oi  # noqa: E402
import scope_routing as sr  # noqa: E402

req = json.load(sys.stdin)
root, clock = Path(req['root']), req['clock']
pins = dict(init_id=req['init_id'], record_sha256=req['record_sha256'], approved_tool_sha256=[req['new_sha']])
out = {'module_files': {m.__name__: m.__file__ for m in (rt, mr)}, 'results': []}


def executor(name, args):
    with open(root / 'actor_calls.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps([name, args]) + '\n')
    return {'ok': True, 'result': {'state': 'SETTLED', 'market_decision_sha256': args.get('market_decision_sha256'),
                                   'quote_id': 'q-fixture', 'total': 900}}      # no validated_quote -> HOLD expected


with patch.object(rt, 'scope_anchor', lambda r: pins), \
        patch.object(rt, 'scope_ledger', lambda r, a: oi.OwnedLedger(Path(r).resolve(), a['init_id'],
                                                                     clock=lambda: clock)), \
        patch.object(sr, 'DEPENDENCIES', {}), patch.object(sr, 'checkout_readiness', lambda r, s, row: []), \
        mr.installed(kit):
    Tb, Mind = kit.Toolbox, kit.Mind
    sdk = next(c for c in Tb.__mro__ if c.__module__ == 'agent_kit' and c.__qualname__ == 'Toolbox')
    base_mind = next(c for c in Mind.__mro__[1:] if 'context' in c.__dict__)
    import price_refresh_hook
    import ops_memory
    # ONLY the terminal SDK Toolbox.run is a spy; MemoryToolbox.call and SDK Toolbox.call run unpatched
    with patch.object(sdk, 'run', lambda s, n, m, a=None, d=None: executor(n, a)), \
            patch.object(base_mind, 'context', lambda s, e: 'BASE'), \
            patch.object(price_refresh_hook, 'maybe_refresh', lambda *a, **k: None):
        tb, mind = object.__new__(Tb), object.__new__(Mind)
        tb.root, tb.ctx, mind.root = root, {'signer': type('Sig', (), {'test_capabilities': staticmethod(lambda on: __import__('contextlib').nullcontext())})()}, root
        tb.tools, tb.stats, tb.dir = {}, {}, root / 'actor_toolbox'
        tb.dir.mkdir(exist_ok=True)
        tb.ops_memory = ops_memory.OpsMemory(root)
        world = (kit.WORLD, kit.FORMAT)
        out['classes'] = [Tb.__name__, Mind.__name__]
        for op in req['ops']:
            if op['op'] == 'context':                    # exact miniapp.post_chat event shape
                evs = [kit.Event(op.get('kind', 'human'), f"a person in your app ({e['user']})",
                                 str(e['text']).strip()[:2000])
                       for e in op['events']]
                out['results'].append(mind.context(evs))
            elif op['op'] == 'run':                      # direct DeskToolbox.run (not .call)
                out['results'].append(tb.run(op['name'], 'live', op['args'], None))
            else:
                out['results'].append(tb.call(op['name'], op['args']))
        out['world_unchanged'] = (kit.WORLD, kit.FORMAT) == world
print(json.dumps(out, default=str))
