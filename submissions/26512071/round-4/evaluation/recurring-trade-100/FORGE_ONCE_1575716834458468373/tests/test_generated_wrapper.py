"""Independent parent fixture adapter for the OFFICIALLY GENERATED wrapper (after the one forge).

  python -s tests/test_generated_wrapper.py [LOGIC_PATH]
LOGIC_PATH defaults to ROOT/tools/demand_quote_guard_100/logic.py (the installed official output). Its exact bytes are
copied into each disposable fixture root (with the pinned candidate helper/modules, archive5, OWNER_APPROVAL) and run
through the SAME real chain as the owned suite: rt.conditional_call -> ticket -> official forge_runner worker
(worker_shim: only httpx -> FakeRPC market) -> conditional/recurring/gas SDK Signer (ephemeral key, FakeRpc) ->
validated == preintent == admitted == paid == confirmed quote id, replay x2 = 0 extra, and every negative = 0 intent/pay.
When LOGIC_PATH is the rendered seam template this is ONLY the human seam oracle, not official positivity.
"""
import hashlib
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DEFAULT = ROOT / 'tools/demand_quote_guard_100/logic.py'
path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
sys.argv = sys.argv[:1]
if not path.is_file():
    print(json.dumps({'generated_logic': str(path), 'state': 'NOT_FORGED'}))
    sys.exit(3)
GEN = path.read_bytes().decode('utf-8')
GEN_SHA = hashlib.sha256(path.read_bytes()).hexdigest()
sys.path.insert(0, str(HERE))
import test_quote_guard as tq  # noqa: E402

tq.HARNESS, tq.HARNESS_SHA = GEN, GEN_SHA
tq.mkroot.__defaults__ = (GEN,)
print('GENERATED_LOGIC', json.dumps({'path': str(path), 'sha256': GEN_SHA,
                                     'is_seam_template': GEN == tq.TMPL.replace('@@HELPER_SHA@@', tq.HELPER_SHA)}), flush=True)


def load():
    s = unittest.TestSuite()
    for cls in (tq.Loader, tq.Worker):
        s.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(cls))
    return s


if __name__ == '__main__':
    r = unittest.TextTestRunner(verbosity=2).run(load())
    sys.exit(0 if r.wasSuccessful() else 1)
