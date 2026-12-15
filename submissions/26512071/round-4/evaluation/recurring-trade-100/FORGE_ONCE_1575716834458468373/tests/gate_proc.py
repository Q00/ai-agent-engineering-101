"""One OS process of the multi-process gate tests: argv = mode root tmp startfile outfile [name]."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_fixture as gf  # noqa: E402

mode, root, tmp, start, outfile = sys.argv[1:6]
name = sys.argv[6] if len(sys.argv) > 6 else gf.ALLOWED
with gf.Installed(root, tmp, crash_in_original=(mode == 'crash')) as fx:
    deadline = time.time() + 60
    while not Path(start).exists() and time.time() < deadline:
        time.sleep(0.005)
    out = fx.toolbox.forge(gf.forge_args(name))
    Path(outfile).write_text(json.dumps({'out': out, 'status': fx.gate.status()}, default=str), encoding='utf-8')
