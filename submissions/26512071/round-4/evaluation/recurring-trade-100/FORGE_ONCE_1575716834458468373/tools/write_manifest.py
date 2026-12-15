"""Writes TASK/SOURCE_MANIFEST.json: sha256 of every owned TASK source/test/tool/request file (not raw logs)."""
import hashlib, json, time
from pathlib import Path
T = Path(__file__).resolve().parents[1]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
FILES = ['forge_gate.py', 'launch_gated.py', 'parent_restart.py', 'apply_release.py', 'send_forge_request_once.py',
         'verify_gate_state.py', 'FORGE_REQUEST.txt', 'PARENT_FROZEN.json', 'BRIEF.md']
man = {'at': time.time(), 'author_model': 'claude-opus-5-5',
       'candidate': {p.name: sha(p) for p in sorted((T / 'candidate').glob('*.py'))},
       'owned': {f: sha(T / f) for f in FILES if (T / f).exists()},
       'tests': {p.relative_to(T).as_posix(): sha(p) for p in sorted((T / 'tests').rglob('*'))
                 if p.is_file() and '__pycache__' not in p.parts},
       'tools': {p.relative_to(T).as_posix(): sha(p) for p in sorted((T / 'tools').glob('*.py'))},
       'helper_sha256_for_wrapper_pin': sha(T / 'candidate' / 'conditional_restock.py')}
(T / 'SOURCE_MANIFEST.json').write_text(json.dumps(man, indent=1), encoding='utf-8')
print(json.dumps(man['candidate']))
