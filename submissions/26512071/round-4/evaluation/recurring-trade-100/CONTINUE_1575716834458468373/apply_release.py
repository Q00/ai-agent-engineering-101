"""Parent-only release of the 4 candidate files. Default / --check-only: read-only report (exit 0 = files consistent
with SOURCE_MANIFEST.json, exit 2 = not deployable yet). --apply requires --approval <json> whose manifest_sha256 equals
sha256(SOURCE_MANIFEST.json) AND whose accepted_wrapper_logic_sha256 equals the installed official
tools/demand_quote_guard_100/logic.py; then copies exactly the 4 files to ROOT. Never writes activation, tools, ledger,
init, approval, cron or actor state. Not invoked by the author."""
import hashlib, json, shutil, sys
from pathlib import Path
T = Path(__file__).resolve().parent
ROOT = T.parents[2]
FILES = ('conditional_restock.py', 'recurring_trade_runtime.py', 'demand_facts.py', 'market_runtime.py')
PROTECTED = ('recurring_trade_guard.py', 'tools/safe_restock_100/logic.py', 'tools/.deprecated/safe_restock_100@5/logic.py',
             'evaluation/recurring-trade-100/OWNER_APPROVAL.json', 'evaluation/recurring-trade-100/PARENT_ACTIVATION_C.json')
WRAPPER = 'tools/demand_quote_guard_100/logic.py'


def sha(p):
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


def check():
    man = json.loads((T / 'SOURCE_MANIFEST.json').read_text(encoding='utf-8'))
    rep = {'manifest_sha256': sha(T / 'SOURCE_MANIFEST.json'),
           'candidate': {f: {'sha256': sha(T / 'candidate' / f), 'manifest': man['candidate'].get(f),
                             'root_now': sha(ROOT / f)} for f in FILES},
           'protected_now': {p: sha(ROOT / p) for p in PROTECTED},
           'wrapper_installed_sha256': sha(ROOT / WRAPPER),
           'quarantined_never_restore_present': [n for n in ('demand_bound_restock_100', 'demand_conditional_restock_100')
                                                 if (ROOT / 'tools' / n).exists()]}
    blockers = [f'candidate_drift:{f}' for f, v in rep['candidate'].items() if v['sha256'] != v['manifest']]
    if rep['wrapper_installed_sha256'] is None:
        blockers.append('official_wrapper_demand_quote_guard_100_not_forged')
    if rep['quarantined_never_restore_present']:
        blockers.append('quarantined_tool_restored')
    rep['blockers'] = blockers
    return rep


def main(argv):
    rep = check()
    if '--apply' not in argv:
        print(json.dumps(rep, indent=1))
        return 0 if not rep['blockers'] else 2
    try:
        ap = json.loads(Path(argv[argv.index('--approval') + 1]).read_text(encoding='utf-8'))
    except (ValueError, IndexError, OSError):
        print('apply refused: --approval <PARENT_APPROVAL.json> required')
        return 3
    if rep['blockers'] or ap.get('manifest_sha256') != rep['manifest_sha256'] \
            or ap.get('accepted_wrapper_logic_sha256') != rep['wrapper_installed_sha256']:
        print('apply refused:', json.dumps({'blockers': rep['blockers'], 'approval': ap}))
        return 3
    for f in FILES:
        shutil.copyfile(T / 'candidate' / f, ROOT / f)
    print(json.dumps({'applied': {f: sha(ROOT / f) for f in FILES}}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
