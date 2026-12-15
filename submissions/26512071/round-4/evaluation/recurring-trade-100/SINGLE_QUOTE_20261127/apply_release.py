"""Candidate release (owned). Default = --check-only (no writes). --apply needs --approval <json> whose
manifest_sha256 equals SOURCE_HASH_MANIFEST.json and whose accepted_executor_logic_sha256 equals the INSTALLED
tools/demand_conditional_restock_100/logic.py; it then copies exactly the 4 candidate files into the root after
re-checking every live pre-hash. It never writes PARENT_ACTIVATION_C.json, never touches tools/, ledger, init,
approval, cron or actors (parent only).  Exit: 0 ok, 2 release blocked, 3 apply refused, 4 drift."""
import argparse, hashlib, json, os, shutil, sys
from pathlib import Path
T = Path(__file__).resolve().parent
ROOT = T.parents[2]
TARGETS = {'candidate/recurring_trade_runtime.py': 'recurring_trade_runtime.py',
           'candidate/demand_facts.py': 'demand_facts.py',
           'candidate/market_runtime.py': 'market_runtime.py',
           'candidate/conditional_restock.py': 'conditional_restock.py'}
LIVE_PRE = {'recurring_trade_runtime.py': 'PRE_FORGE_STATE', 'market_runtime.py': 'PRE_FORGE_STATE',
            'demand_facts.py': None, 'conditional_restock.py': None}   # None = must not exist yet
EXECUTOR = 'tools/demand_conditional_restock_100/logic.py'
UNCHANGED = ['recurring_trade_guard.py', 'tools/safe_restock_100/logic.py', 'tools/.deprecated/safe_restock_100@5/logic.py',
             'evaluation/recurring-trade-100/OWNER_APPROVAL.json', '.kit/recurring_trade_100_v1.sqlite3']


def sha(p):
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--check-only', action='store_true')
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--approval')
    ap.add_argument('--receipt', default=str(T / 'CHECK_ONLY_RECEIPT.json'))
    a = ap.parse_args(argv)
    man = json.loads((T / 'SOURCE_HASH_MANIFEST.json').read_text(encoding='utf-8'))
    pre = json.loads((T / 'raw/PRE_FORGE_STATE.json').read_text(encoding='utf-8'))['files']
    rec = {'mode': 'apply' if a.apply else 'check_only', 'root': str(ROOT), 'targets': TARGETS, 'problems': [],
           'blockers': []}
    for src, dst in TARGETS.items():
        if sha(T / src) != man['files'].get(src):
            rec['problems'].append(f'candidate_drift:{src}')
    live = {dst: sha(ROOT / dst) for dst in TARGETS.values()}
    rec['live_now'] = live
    expect_live = {k: (pre[k] if v == 'PRE_FORGE_STATE' else v) for k, v in LIVE_PRE.items()}
    for dst, h in expect_live.items():
        if live[dst] != h:
            rec['problems'].append(f'live_target_drift:{dst}')
    for f in UNCHANGED:
        if sha(ROOT / f) != pre.get(f):
            rec['problems'].append(f'protected_drift:{f}')
    rec['installed_executor_sha256'] = ex = sha(ROOT / EXECUTOR)
    acc = man.get('accepted_executor_logic_sha256')
    if not acc or ex not in acc:
        rec['blockers'].append('official forged executor not accepted (v1/v2 semantic rejection; see RESULT.json)')
    rec['manifest_sha256'] = sha(T / 'SOURCE_HASH_MANIFEST.json')
    code = 4 if rec['problems'] else (2 if rec['blockers'] else 0)
    if a.apply:
        appr = json.loads(Path(a.approval).read_text(encoding='utf-8')) if a.approval else {}
        if code or appr.get('manifest_sha256') != rec['manifest_sha256'] \
                or appr.get('accepted_executor_logic_sha256') != ex:
            rec['apply'] = 'refused'
            code = 3
        else:
            for src, dst in TARGETS.items():
                tmp = ROOT / (dst + '.release_tmp')
                shutil.copyfile(T / src, tmp)
                os.replace(tmp, ROOT / dst)
            rec['apply'] = {dst: sha(ROOT / dst) for dst in TARGETS.values()}
    rec['exit'] = code
    Path(a.receipt).write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({'exit': code, 'problems': rec['problems'], 'blockers': rec['blockers']}, ensure_ascii=False))
    return code


if __name__ == '__main__':
    sys.exit(main())
