"""Wiring finalizer: (1) ONE read-only official contract check (skipped if its snapshot already exists), (2) staged
pins for the wiring deltas, (3) every suite as its own subprocess with its real returncode, (4) WIRING_RESULT.json +
NEXT_PARENT_PACKET.json. Writes stage only. No root writes, no install, no money, no actor change."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[2]
REL = 'evaluation/recurring-trade-100/SCOPE_EXPANSION_1575830041672032368'
PY = str(ROOT / '.venv/Scripts/python.exe')
ENV = 'Git Bash: env -u PYTHONHOME -u PYTHONPATH PYTHONNOUSERSITE=1; interpreter -s; cwd ROOT'
FOUR = ('recurring_trade_runtime.py', 'market_runtime.py', 'conditional_restock.py', 'demand_facts.py')
STAGED = ('make_candidate.py', 'rt_scope_block.py', 'actor_fixture_proc.py', 'owned_integration.py', 'scope_apply.py',
          'test_owned_integration.py', 'test_wiring_candidate.py', 'finalize_wiring.py', 'scope_launch_candidate.py', 'PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json', 'GENERATION_REQUEST.txt') + tuple('candidate/' + n for n in FOUR)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def shape(x, depth=0):
    """Types/keys/counts only - never values."""
    if isinstance(x, dict):
        return {'type': 'object', 'keys': sorted(x)[:40]} if depth else \
            {'type': 'object', 'keys': sorted(x)[:40], 'children': {k: shape(v, 1) for k, v in list(x.items())[:40]}}
    if isinstance(x, list):
        keys = sorted({k for r in x if isinstance(r, dict) for k in r})
        return {'type': 'array', 'len': len(x), 'row_keys': keys[:60],
                'row_types': sorted({type(r).__name__ for r in x})}
    return {'type': type(x).__name__}


def contract_check():
    out = STAGE / 'OFFICIAL_CONTRACT_SHAPE.json'
    if out.exists():
        return json.loads(out.read_text(encoding='utf-8'))
    sys.path[:0] = [str(STAGE), str(ROOT)]
    import scope_amendment_guard as sa
    rec = {'schema': 'official-contract-shape-v1', 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'once': True,
           'note': 'sanitized: keys/types/counts only; no values, no tokens, no join, no key reads'}
    try:
        raw = sa.official_catalog_get()
        body = json.loads(raw)
        rows = body if isinstance(body, list) else next((body[k] for k in ('items', 'catalog', 'products', 'rows')
                                                         if isinstance(body, dict) and isinstance(body.get(k), list)), None)
        rec['official_catalog_get'] = dict(ok=True, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                                           shape=shape(body), rows_found=rows is not None,
                                           candidate_parser_rows=None)
        sys.path.insert(0, str(STAGE / 'candidate'))
        import importlib.util
        spec = importlib.util.spec_from_file_location('cand_df', STAGE / 'candidate/demand_facts.py')
        df = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(df)
        parsed = df.scope_catalog_rows(raw)
        rec['official_catalog_get']['candidate_parser_rows'] = len(parsed)
        rec['official_catalog_get']['candidate_parser_keys'] = sorted({k for r in parsed for k in r})
    except Exception as e:
        rec['official_catalog_get'] = dict(ok=False, error=type(e).__name__, detail=str(e)[:200])
    try:
        d = json.loads(sa.owned_demand_collect(ROOT))
        obs = d.get('observations') or []
        rec['owned_demand_collect'] = dict(ok=True, shape=shape(d), observations=len(obs),
                                           with_ref=sum(1 for o in obs if isinstance(o, dict) and isinstance(o.get('ref'), str)),
                                           sources={k: (v or {}).get('state') for k, v in (d.get('sources') or {}).items()})
    except Exception as e:
        rec['owned_demand_collect'] = dict(ok=False, error=type(e).__name__, detail=str(e)[:200])
    out.write_text(json.dumps(rec, indent=1, sort_keys=True), encoding='utf-8')
    return rec


SUITES = [
    ('original_guard_27', 'evaluation/recurring-trade-100/test_recurring_trade_guard.py'),
    ('scope_amendment', REL + '/test_scope_amendment.py'),
    ('scope_routing', REL + '/test_scope_routing.py'),
    ('scope_forge_gate', REL + '/test_scope_forge_gate.py'),
    ('owned_integration_20', REL + '/test_owned_integration.py'),
    ('wiring_candidate', REL + '/test_wiring_candidate.py'),
]


def run_all():
    runs = []
    for name, rel in SUITES + [('scope_apply_check', REL + '/scope_apply.py'),
                               ('candidate_launch_preflight', REL + '/scope_launch_candidate.py')]:
        argv = [PY, '-s', rel] + {'scope_apply_check': ['--check'], 'candidate_launch_preflight': ['--preflight']}.get(name, ['-v'])
        p = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True, timeout=900)
        f = STAGE / f'RUN_wiring_{name}.txt'
        f.write_text(p.stdout + '\n--- stderr ---\n' + p.stderr, encoding='utf-8')
        m = re.search(r'Ran (\d+) tests?', p.stderr)
        res = re.findall(r'^(OK.*|FAILED.*)$', p.stderr, re.M)
        runs.append(dict(name=name, argv=argv, exit=p.returncode, file=f.name, sha256=sha(f),
                         ran=int(m.group(1)) if m else None, result=res[-1] if res else None))
    return runs


if __name__ == '__main__':
    pins = {n: sha(STAGE / n) for n in STAGED}
    (STAGE / 'WIRING_STAGED_PINS.json').write_text(json.dumps(pins, indent=1, sort_keys=True), encoding='utf-8')
    contract = contract_check()
    runs = run_all()
    man = json.loads((STAGE / 'candidate/CANDIDATE_MANIFEST.json').read_text(encoding='utf-8'))
    root_now = {n: sha(ROOT / n) for n in FOUR + ('recurring_trade_guard.py',)}
    root_unchanged = all(root_now[n] == man[n]['root_sha256'] for n in FOUR)
    green = all(r['exit'] == 0 for r in runs )
    print(json.dumps(dict(runs=[(r['name'], r['exit'], r['ran'], r['result']) for r in runs],
                          root_unchanged=root_unchanged, contract={k: contract.get(k, {}).get('ok')
                                                                   for k in ('official_catalog_get', 'owned_demand_collect')}),
                     indent=1))
    (STAGE / 'tmp/finalize_state.json').write_text(json.dumps(dict(runs=runs, root_now=root_now, man=man, pins=pins,
                                                                   root_unchanged=root_unchanged, green=green),
                                                              indent=1), encoding='utf-8')
