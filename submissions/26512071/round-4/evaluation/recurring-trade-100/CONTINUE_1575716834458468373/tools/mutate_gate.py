"""Mutation check for native_quote_gate: each mutant is a copy of candidate/ under tmp/ with ONE source edit; the owned
suite must fail for every mutant (killed). Writes raw/MUTATION.json. Never touches candidate/ or root."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
T = Path(__file__).resolve().parents[1]; R = T.parents[2]; PY = str(R / '.venv/Scripts/python.exe')
M = [('no_grade_check', "        if g != t['grade']:\n            return 'grade_mismatch'\n", ''),
     ('no_resale_bound', " or er > t['max_credits'] or total > MAX_CREDITS", ' or total > MAX_CREDITS'),
     ('no_life_check', "if exp <= now or exp - now < t['min_life_s']:", 'if exp <= now:'),
     ('bool_expiry_ok', "            if not _num(exp):", "            if not (_num(exp) or isinstance(exp, bool)):"),
     ('no_lease_sha', "                and lease.get('ticket_sha256') == hashlib.sha256(raw).hexdigest()\n", ''),
     ('no_prior_check', "        if prior != t['prior_settlement']:", "        if False:"),
     ('grade_none_ok', "        if not (isinstance(g, str) and g):\n            return 'grade_unconfirmed'\n", ''),
     ('record_overwrite', "f'demand_validation_{sku}.c{N}.json', 'x'", "f'demand_validation_{sku}.c{N}.json', 'w'")]
out = {}
for name, a, b in M:
    d = Path(tempfile.mkdtemp(dir=T / 'tmp')) / 'candidate'
    shutil.copytree(T / 'candidate', d, ignore=shutil.ignore_patterns('__pycache__'))
    f = d / 'conditional_restock.py'; s = f.read_text(encoding='utf-8'); assert s.count(a) == 1, name
    f.write_text(s.replace(a, b), encoding='utf-8')
    env = dict(os.environ, QG_CAND=str(d), TEMP=str(T / 'tmp'), TMP=str(T / 'tmp'))
    p = subprocess.run([PY, '-I', str(T / 'tests/test_quote_guard.py')], cwd=T, env=env, capture_output=True, text=True,
                       encoding='utf-8', timeout=600)
    out[name] = {'killed': p.returncode != 0, 'tail': [l for l in p.stderr.splitlines() if l.startswith(('Ran', 'OK', 'FAILED'))]}
    shutil.rmtree(d.parent, ignore_errors=True)
(T / 'raw' / 'MUTATION.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
print(json.dumps(out)); sys.exit(0 if all(v['killed'] for v in out.values()) else 1)
