"""Parent-only release of the 4 candidate files (TASK copy; fixes the PREV frozen-hash gap).

Default / --check-only: read-only (exit 0 = deployable, 2 = blocked). ORDER: (1) every protected file's ACTUAL bytes
must equal the frozen snapshot (PARENT_FROZEN.json + PARENT_LIVE_BEFORE.json['hashes'] -- .kit ledgers/init markers,
restock_records, checkout_*, approvals -- both pinned by sha below, plus the two pinned native sources; only the actor
generation.json is excluded because the authorized replacement rewrites it);
any drift/missing/unreadable -> blocked immediately, candidate release is not even considered. (2) candidate/manifest,
(3) official wrapper presence, quarantine. --apply additionally needs --approval <json> whose manifest_sha256 and
accepted_wrapper_logic_sha256 match; it re-runs the full check and copies exactly the 4 files. All reads go through
read_bytes() (tests patch it in memory). Never writes activation, tools, ledger, init, approval, cron or actor state.
Not invoked by the author."""
import hashlib, json, shutil, sys
from pathlib import Path
T = Path(__file__).resolve().parent
ROOT = T.parents[2]
FILES = ('conditional_restock.py', 'recurring_trade_runtime.py', 'demand_facts.py', 'market_runtime.py')
FROZEN_FILE = T / 'PARENT_FROZEN.json'
FROZEN_FILE_SHA = '2a2b1dfdb5ac8977bf4823183dd3a6cbb8ce042716913f4ec5c4938625bb93c3'
LIVE_BEFORE_FILE = T / 'PARENT_LIVE_BEFORE.json'
LIVE_BEFORE_SHA = '2facc63c445c3194b38d46d2bd397f2532d2a1dd28471952da2c72963a879a10'
LIVE_BEFORE_EXCLUDED = ('evaluation/forum-engagement-claude/generation.json',)
NATIVE_PINS = {'tools/safe_restock_100/logic.py': '56a5c0b0823f9931c9d384b9802f7874af3acda4e6961e9dda8910e719cf10aa',
               'tools/.deprecated/safe_restock_100@5/logic.py': 'bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c'}
PROTECTED = ('recurring_trade_guard.py', 'tools/safe_restock_100/logic.py', 'tools/.deprecated/safe_restock_100@5/logic.py',
             'evaluation/recurring-trade-100/OWNER_APPROVAL.json', 'evaluation/recurring-trade-100/PARENT_ACTIVATION_C.json',
             'gas_budget_guard.py', 'recurring_trade_runtime.py', 'market_runtime.py', 'agent.json',
             '.kit/recurring_trade_100_v1.sqlite3', '.kit/recurring_trade_100_v1.sqlite3.init.json',
             '.kit/demand_led_small_lot_50_v1.sqlite3', '.kit/demand_led_small_lot_50_v1.sqlite3.init.json',
             'checkout_journal.json', 'checkout_state_v3.json')
WRAPPER = 'tools/demand_quote_guard_100/logic.py'


def read_bytes(p):
    return Path(p).read_bytes()


def sha(p):
    try:
        return hashlib.sha256(read_bytes(p)).hexdigest()
    except OSError:
        return None


def frozen_snapshot():
    """{absolute path: sha}; raises ValueError if the snapshot file itself is not the pinned one."""
    raw = read_bytes(FROZEN_FILE)
    if hashlib.sha256(raw).hexdigest() != FROZEN_FILE_SHA:
        raise ValueError('frozen_snapshot_file_tampered')
    snap = {str(Path(k).resolve()).lower(): v for k, v in json.loads(raw.decode('utf-8')).items()}
    raw = read_bytes(LIVE_BEFORE_FILE)
    if hashlib.sha256(raw).hexdigest() != LIVE_BEFORE_SHA:
        raise ValueError('live_before_snapshot_file_tampered')
    live = json.loads(raw.decode('utf-8'))
    skip = {str((ROOT / x).resolve()).lower() for x in LIVE_BEFORE_EXCLUDED}
    for rel, v in live['hashes'].items():
        k = str((ROOT / rel).resolve()).lower()
        if k in skip:
            continue
        if snap.setdefault(k, v) != v:
            raise ValueError('frozen_and_live_before_disagree:' + rel)
    for rel, v in NATIVE_PINS.items():
        snap.setdefault(str((ROOT / rel).resolve()).lower(), v)
    return snap


def frozen_check():
    try:
        snap = frozen_snapshot()
    except (OSError, ValueError) as e:
        return {'frozen_ok': False, 'blockers': ['frozen_snapshot_unavailable:' + str(e)[:80]]}
    blockers = []
    for rel in PROTECTED:
        if str((ROOT / rel).resolve()).lower() not in snap:
            blockers.append('protected_not_in_frozen_snapshot:' + rel)
    drift = {}
    for path, want in sorted(snap.items()):
        got = sha(path)
        if got != want:
            drift[path] = {'frozen': want, 'actual': got}
            blockers.append('protected_drift:' + path)
    return {'frozen_ok': not blockers, 'checked': len(snap), 'drift': drift, 'blockers': blockers}


def check():
    rep = {'frozen': frozen_check()}
    if not rep['frozen']['frozen_ok']:
        rep['blockers'] = list(rep['frozen']['blockers'])
        rep['candidate_considered'] = False
        return rep
    rep['candidate_considered'] = True
    man = json.loads(read_bytes(T / 'SOURCE_MANIFEST.json').decode('utf-8'))
    rep.update({'manifest_sha256': sha(T / 'SOURCE_MANIFEST.json'),
                'candidate': {f: {'sha256': sha(T / 'candidate' / f), 'manifest': man['candidate'].get(f),
                                  'root_now': sha(ROOT / f)} for f in FILES},
                'wrapper_installed_sha256': sha(ROOT / WRAPPER),
                'quarantined_never_restore_present': [n for n in ('demand_bound_restock_100', 'demand_conditional_restock_100')
                                                      if (ROOT / 'tools' / n).exists()]})
    blockers = [f'candidate_drift:{f}' for f, v in rep['candidate'].items() if v['sha256'] != v['manifest'] or v['sha256'] is None]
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
        ap = json.loads(read_bytes(argv[argv.index('--approval') + 1]).decode('utf-8'))
    except (ValueError, IndexError, OSError):
        print('apply refused: --approval <PARENT_APPROVAL.json> required')
        return 3
    if rep['blockers'] or ap.get('manifest_sha256') != rep.get('manifest_sha256') \
            or ap.get('accepted_wrapper_logic_sha256') != rep.get('wrapper_installed_sha256'):
        print('apply refused:', json.dumps({'blockers': rep['blockers'], 'approval': ap}))
        return 3
    for f in FILES:
        shutil.copyfile(T / 'candidate' / f, ROOT / f)
    print(json.dumps({'applied': {f: sha(ROOT / f) for f in FILES}}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
