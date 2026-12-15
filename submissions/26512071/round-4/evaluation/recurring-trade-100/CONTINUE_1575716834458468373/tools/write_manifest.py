"""Writes SOURCE_MANIFEST.json (exact SHA-256 of candidate, tests, tools, apply script, and the seam harness bound to the
current helper bytes). Writes only inside this TASK."""
import hashlib, json, time
from pathlib import Path
T = Path(__file__).resolve().parents[1]


def h(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


helper = h(T / 'candidate/conditional_restock.py')
tmpl = (T / 'tests/fixtures/seam_harness_logic.py.tmpl').read_text(encoding='utf-8')
man = {'at': time.time(), 'author_model': 'claude-opus-5-5',
       'candidate': {f: h(T / 'candidate' / f) for f in ('conditional_restock.py', 'recurring_trade_runtime.py',
                                                         'demand_facts.py', 'market_runtime.py')},
       'predecessor_candidate': json.loads((T / 'CHECKPOINT.json').read_text(encoding='utf-8'))['predecessor_candidate'],
       'tests': {p.relative_to(T).as_posix(): h(p) for p in sorted((T / 'tests').rglob('*'))
                 if p.is_file() and '__pycache__' not in p.parts},
       'tools': {p.relative_to(T).as_posix(): h(p) for p in sorted((T / 'tools').glob('*.py'))},
       'apply_release.py': h(T / 'apply_release.py'),
       'helper_sha256_for_wrapper_pin': helper,
       'seam_harness_bound_sha256': hashlib.sha256(tmpl.replace('@@HELPER_SHA@@', helper).encode('utf-8')).hexdigest()}
(T / 'SOURCE_MANIFEST.json').write_text(json.dumps(man, indent=1), encoding='utf-8')
print(json.dumps({k: man[k] for k in ('candidate', 'helper_sha256_for_wrapper_pin', 'seam_harness_bound_sha256')}, indent=1))
