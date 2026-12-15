"""Parent-owned release of DEMAND_FIRST_20261127. DEFAULT IS CHECK-ONLY (no writes anywhere).
Apply only with:  python -I apply_release.py --apply --approve <MANIFEST.json sha256>
- refuses if ANY manifest source differs, BASELINE.json differs from the manifest pin, ANY pinned baseline input in ROOT
  (runtime, guard, B1, market_runtime, ops_memory, tests, PARENT_RELEASE_URGENT/ACTIVATION/OWNER_APPROVAL/APPLIED, tool
  logic) drifted, or ROOT/demand_facts.py already exists with other bytes;
- backs up every protected parent release/activation/approval file + runtime into ./release_backup/ WITHOUT overwriting
  an existing backup (an existing backup with different bytes refuses), re-verifying each before copying;
- copies ONLY recurring_trade_runtime.py + demand_facts.py + market_runtime.py (GuardMind.context + review_context) into
  ROOT; the running actor keeps the old code until the parent independently activates and reloads; never touches activation, OWNER_APPROVAL, ledgers,
  signatures, init, trust/pin files or tools. The new runtime's load_activation REQUIRES demand_facts_sha256, which the
  current activation lacks, so it is INERT (fail closed) until the parent adds that pin AND re-signs runtime_sha256."""
import argparse, hashlib, json, shutil, sys
from pathlib import Path

TASK = Path(__file__).resolve().parent
ROOT = TASK.parents[2]
FILES = ('recurring_trade_runtime.py', 'demand_facts.py', 'market_runtime.py')
EV = 'evaluation/recurring-trade-100/'
PROTECTED = (EV + 'PARENT_RELEASE_URGENT.json', EV + 'PARENT_ACTIVATION_C.json', EV + 'OWNER_APPROVAL.json',
             EV + 'ACTIVATION_APPLIED.json', 'recurring_trade_runtime.py')
BACKED_UP = PROTECTED + ('market_runtime.py',)        # live GuardMind consumer: baseline-pinned, backed up, replaced
NEXT = ('parent (not this worker) adds demand_facts_sha256 + market_runtime_sha256=<MANIFEST activation_requires> to the '
        'activation AND re-signs runtime_sha256, reviews, then reloads the actor; until both pins match the runtime refuses execute; even then '
        'every demand execute is held until a separately reviewed authenticated same-quote bridge exists')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None


def check(task=TASK, root=ROOT):
    task, root = Path(task), Path(root)
    man = json.loads((task / 'MANIFEST.json').read_text(encoding='utf-8'))
    base = json.loads((task / 'BASELINE.json').read_text(encoding='utf-8'))['files']
    errs = []
    for rel, h in sorted(man['sources'].items()):
        if sha(task / rel) != h:
            errs.append('candidate_drift:' + rel)
    for f in FILES:
        if 'candidate/' + f not in man['sources']:
            errs.append('manifest_missing:' + f)
    if man.get('baseline_sha256') != sha(task / 'BASELINE.json'):
        errs.append('baseline_file_drift')
    if (man.get('activation_requires') or {}).get('demand_facts_sha256') != man['sources'].get('candidate/demand_facts.py'):
        errs.append('manifest_demand_pin_missing')
    req = man.get('activation_requires') or {}
    for k, f in (('runtime_sha256', 'recurring_trade_runtime.py'), ('market_runtime_sha256', 'market_runtime.py')):
        if req.get(k) != man['sources'].get('candidate/' + f):
            errs.append('manifest_pin_missing:' + k)
    for rel in BACKED_UP:
        if rel not in base:
            errs.append('protected_not_pinned:' + rel)
    for rel, h in sorted(base.items()):
        if sha(root / rel) != h:
            errs.append('release_input_drift:' + rel)
    live_df = sha(root / 'demand_facts.py')
    if live_df not in (None, man['sources'].get('candidate/demand_facts.py')):
        errs.append('live_demand_facts_exists_with_other_bytes')
    return errs, sha(task / 'MANIFEST.json')


def backup(root, bk):
    bk.mkdir(exist_ok=True)
    for rel in BACKED_UP:
        src = root / rel
        if not src.exists():
            continue
        data, dst = src.read_bytes(), bk / (rel.replace('/', '__') + '.orig')
        if dst.exists():
            if dst.read_bytes() != data:
                return 'existing_backup_differs:' + rel
            continue
        dst.write_bytes(data)
        if dst.read_bytes() != data:
            return 'backup_mismatch:' + rel
    return None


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
    bad = backup(ROOT, TASK / 'release_backup')
    if bad:
        print('refused: ' + bad)
        return 4
    for f in FILES:
        tmp = ROOT / (f + '.release_tmp')
        shutil.copyfile(TASK / 'candidate' / f, tmp)
        if sha(tmp) != sha(TASK / 'candidate' / f):
            tmp.unlink()
            print('refused: copy mismatch ' + f)
            return 5
        tmp.replace(ROOT / f)
    print(json.dumps({'applied': list(FILES), 'backup': str(TASK / 'release_backup'), 'next': NEXT}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
