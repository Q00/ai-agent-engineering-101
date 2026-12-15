"""Parent-owned release of DEMAND_FIRST_20261127. DEFAULT IS CHECK-ONLY (no writes anywhere).
Apply only with:  python -I apply_release.py --apply --approve <MANIFEST.json sha256>
- refuses if candidate bytes differ from MANIFEST.json, or live ROOT/recurring_trade_runtime.py differs from BASELINE.json
  (drift), or ROOT/demand_facts.py already exists with other bytes;
- backs up the live runtime bytes into ./release_backup/ and re-verifies them before copying;
- copies ONLY recurring_trade_runtime.py + demand_facts.py into ROOT; never touches PARENT_ACTIVATION_C.json, OWNER_APPROVAL,
  ledgers, signatures, init, trust/pin files or tools. Because runtime_sha256 then differs from the activation, the runtime
  is INERT (fail closed) until the parent re-signs activation and reloads the actor. Nothing enables trading."""
import argparse, hashlib, json, shutil, sys
from pathlib import Path

TASK = Path(__file__).resolve().parent
ROOT = TASK.parents[2]
FILES = ('recurring_trade_runtime.py', 'demand_facts.py')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None


def check():
    man = json.loads((TASK / 'MANIFEST.json').read_text(encoding='utf-8'))
    base = json.loads((TASK / 'BASELINE.json').read_text(encoding='utf-8'))['files']
    errs = []
    for f in FILES:
        if sha(TASK / 'candidate' / f) != man['sources']['candidate/' + f]:
            errs.append('candidate_drift:' + f)
    if sha(ROOT / 'recurring_trade_runtime.py') != base['recurring_trade_runtime.py']:
        errs.append('live_runtime_drift_from_baseline')
    live_df = sha(ROOT / 'demand_facts.py')
    if live_df not in (None, man['sources']['candidate/demand_facts.py']):
        errs.append('live_demand_facts_exists_with_other_bytes')
    for f in ('recurring_trade_guard.py', 'restock_price_integration.py', 'evaluation/recurring-trade-100/PARENT_ACTIVATION_C.json'):
        if sha(ROOT / f) != base.get(f):
            errs.append('release_input_drift:' + f)
    return errs, sha(TASK / 'MANIFEST.json')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--approve', default=None, help='sha256 of MANIFEST.json, typed by the parent')
    a = ap.parse_args()
    errs, msha = check()
    print(json.dumps({'mode': 'apply' if a.apply else 'check_only', 'errors': errs, 'manifest_sha256': msha}))
    if errs:
        return 2
    if not a.apply:
        return 0
    if a.approve != msha:
        print('refused: --approve must equal MANIFEST.json sha256')
        return 3
    bk = TASK / 'release_backup'
    bk.mkdir(exist_ok=True)
    orig = (ROOT / 'recurring_trade_runtime.py').read_bytes()
    (bk / 'recurring_trade_runtime.py.orig').write_bytes(orig)
    if (bk / 'recurring_trade_runtime.py.orig').read_bytes() != orig:
        print('refused: backup mismatch')
        return 4
    for f in FILES:
        tmp = ROOT / (f + '.release_tmp')
        shutil.copyfile(TASK / 'candidate' / f, tmp)
        if sha(tmp) != sha(TASK / 'candidate' / f):
            tmp.unlink()
            print('refused: copy mismatch ' + f)
            return 5
        tmp.replace(ROOT / f)
    print(json.dumps({'applied': list(FILES), 'backup': str(bk), 'next': 'parent re-signs activation runtime_sha256, '
                      'then reloads actor; until then the runtime refuses execute (activation mismatch)'}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
