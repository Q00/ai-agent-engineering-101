"""Hash read-only inputs (candidate, SALE sources/fixtures, HOLD launch sources, SDK). Usage: hash_inputs.py OUT.json"""
import glob, hashlib, json, sys
from pathlib import Path
B = Path(__file__).resolve().parent.parent
SDK = B.parents[5] / 'scripts' / 'round4'
fs = [B / 'BOOTSTRAP_SEAM_20261201_0318' / n for n in ('bootstrap_candidate.py', 'test_bootstrap_candidate.py')] \
    + [Path(p) for p in sorted(glob.glob(str(B / 'SALE_NATIVE_OPUS_20261201' / '*.py')))] \
    + [B / n for n in ('hold_maintenance.py', 'PARENT_HOLD_LAUNCH.py', 'parentbootstrap_helper.py', 'CONTINUOUS_OPERATIONS.md')] \
    + [SDK / n for n in ('agent_kit.py', 'market_kit.py', 'maroo.py', 'forge_runner.py')]
h = {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in fs}
Path(sys.argv[1]).write_text(json.dumps(h, indent=1), encoding='utf-8'); print(len(h), 'files')
