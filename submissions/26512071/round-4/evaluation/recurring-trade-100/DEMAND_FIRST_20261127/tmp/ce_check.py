"""Re-evaluates the parent's six V1 counterexamples against the corrected candidate (does not overwrite parent file)."""
import json, sys
from pathlib import Path
T = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(T / 'candidate'), str(T.parents[2])]
src = (T / 'parent_counterexamples_v1.py').read_text(encoding='utf-8')
src = src.split("out={k:", 1)[0].replace("T=Path(__file__).resolve().parent;R=T.parents[2]", "T=Path(%r);R=T" % str(T.parents[2]))
g = {}
exec(src, g)
d = g['d']
assert Path(d.__file__).resolve() == T / 'candidate' / 'demand_facts.py', d.__file__
print(json.dumps({k: d.validate_demand_match(g['dm'], g['a'], g['l'], z[0], z[1], z[2], g['n']) for k, z in g['cases'].items()}))
