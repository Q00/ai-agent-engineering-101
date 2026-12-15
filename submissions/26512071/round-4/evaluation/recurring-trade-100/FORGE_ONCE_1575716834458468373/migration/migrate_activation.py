"""PARENT-ONLY activation-producer migration for the FORGE_ONCE candidate (replaces the historical ACTIVATE_URGENT
producer, which predates the conditional dependency pins the candidate load_activation requires).

  migrate_activation.py [--root R] [--check-only]          default; read-only. exit 0 = migratable, 2 = blocked
  migrate_activation.py [--root R] status                   read-only: activation/loader/run-pin state
  migrate_activation.py [--root R] approval-template --out P      writes accepted:false approval bound to the check
  migrate_activation.py [--root R] approve --confirm BINDING --out P   PARENT approval generation (accepted:true)
  migrate_activation.py [--root R] --apply --approval P [--attest-no-live-actor]
  migrate_activation.py [--root R] run-pin-template --out P       accepted:false forge-gate run pin template
  migrate_activation.py [--root R] run-pin-approve --confirm LOGIC_SHA   PARENT final: writes STAGE/PARENT_RUN_ACCEPTANCE.json
  migrate_activation.py [--root R] release-apply --approval P     refuses accepted!=true, then runs apply_release.py --apply

Check: guard bytes, the SAME ledger (init marker raw sha + init_id + DB raw sha, no unresolved, remaining == cap -
spent), the SAME owner approval raw sha (never renewed / re-approved), released ROOT sources == SOURCE_MANIFEST ==
pinned candidate, wrapper logic/permission, helper, native, archived native, b1. The planned activation keeps every
legacy key/value (schema, mandate, accepted, guard, b1, executor, init_id) and adds every pin the candidate
load_activation reads, all from current RAW BYTE sha256. Apply writes ONLY evaluation/recurring-trade-100/
PARENT_ACTIVATION_C.json (atomic replace) + an O_EXCL receipt under STAGE/migration/receipts, then re-hashes every
source and runs the released runtime's load_activation/status in a clean subprocess; any mismatch restores the
previous bytes. Never touches ledger, init, owner approval, cron, tools, actor or network.
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_REL = 'evaluation/recurring-trade-100/FORGE_ONCE_1575716834458468373'
DEFAULT_ROOT = HERE.parents[3]
ACTIVATION_REL = 'evaluation/recurring-trade-100/PARENT_ACTIVATION_C.json'
OWNER_REL = 'evaluation/recurring-trade-100/OWNER_APPROVAL.json'
RUN_PIN_REL = STAGE_REL + '/PARENT_RUN_ACCEPTANCE.json'
GATE_MARKER_REL = STAGE_REL + '/logs/gate_marker.json'
APPROVAL_SCHEMA = 'recurring-activation-migration-approval-v1'
FILES = ('conditional_restock.py', 'recurring_trade_runtime.py', 'demand_facts.py', 'market_runtime.py')
ALLOWED, MARKER = 'demand_quote_guard_100', 'FORGE_ONCE_1575716834458468373/forge_gate/v1'   # == forge_gate
CAP_WEI = 100 * 10 ** 18

# production pins (current raw bytes, read 2026-11-27; frozen89 / PARENT_LIVE_BEFORE / FINAL_PARENT_RECEIPT)
PROD = {
    'guard': ('recurring_trade_guard.py', '51ed97fb1b3f83e2beb1a1c333fc83a6eaec5e43c7c4dd32024696f3354e931f'),
    'b1': ('restock_price_integration.py', 'f641aef09e781335754bd69eccd7297fed43ee9836304e034648614f345cfe53'),
    'native': ('tools/safe_restock_100/logic.py', '56a5c0b0823f9931c9d384b9802f7874af3acda4e6961e9dda8910e719cf10aa'),
    'archive': ('tools/.deprecated/safe_restock_100@5/logic.py', 'bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c'),
    'wrapper_logic': ('tools/demand_quote_guard_100/logic.py', 'c6f3e58c7044668d6792ca376cbe2a3373a616d2863434463b899397dad98976'),
    'wrapper_permission': ('tools/demand_quote_guard_100/permission.yml', '5a5bc75377787ecf443d4a6387fb7ee5c9aab6ead205da94704fde2681e3877c'),
    'helper': ('conditional_restock.py', '54f3c228bdb92f76314dd4df91f02bf5fa5b2b786f3e4c70af1cb2b0d1beb97a'),
    'runtime': ('recurring_trade_runtime.py', '9133500ebe0621598872f08fe3c9b323218edf10792ba348335b25cdee371764'),
    'demand_facts': ('demand_facts.py', 'f60b3f0dfb593c21fcc8850b1ad382adaae1400a67d6b322eb29fb917072dca8'),
    'market': ('market_runtime.py', '8a21dc7a7dc204824bda0ab31ff97ee7c4cc48cb570e4852de79813f8f1ed7ef'),
    'owner_approval': (OWNER_REL, 'cccb8e4607ac745b0e0afd42533a7c53062e4b32c1d85eb9d91399f632274927'),
    'init_marker': ('.kit/recurring_trade_100_v1.sqlite3.init.json', '81b896a38be8aef34779e6d8b2a24a915746c9a4c38828a270a24f886be3fc77'),
    'ledger_db': ('.kit/recurring_trade_100_v1.sqlite3', '40b3a95c9f7e5ae17a67c089ab45eb8c737d777b00edfb983bf47dfe6e864874'),
    'source_manifest': (STAGE_REL + '/SOURCE_MANIFEST.json', None),        # bound by digest below, value checked
}
PROD_INIT_ID = '220c8154419839e0ba505ae653543794'
LEGACY_ACTIVATION_SHA = 'fde8238adf22ebbe7d6ca8177cc2bfad9ef3ccbb9a7f1b015cb4bbdee593ed91'
CANDIDATE_KEYS = {'helper': 'conditional_restock.py', 'runtime': 'recurring_trade_runtime.py',
                  'demand_facts': 'demand_facts.py', 'market': 'market_runtime.py'}


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha(p):
    try:
        return sha_bytes(Path(p).read_bytes())
    except OSError:
        return None


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def activation_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + '\n').encode('utf-8')   # ACTIVATE_URGENT layout


def ledger_view(root):
    """Read-only (sqlite mode=ro) equivalent of RecurringLedger.snapshot(): spent/remaining/unresolved."""
    db = Path(root) / PROD['ledger_db'][0]
    con = sqlite3.connect(f'file:{db.as_posix()}?mode=ro', uri=True)
    try:
        rows = con.execute('select i.id, i.total_wei, o.status from intents i left join outcomes o '
                           'on o.intent_id = i.id order by i.id').fetchall()
    finally:
        con.close()
    spent = sum(int(r[1]) for r in rows)
    return {'intents': len(rows), 'spent_wei': str(spent), 'remaining_wei': str(CAP_WEI - spent),
            'unresolved': [r[0] for r in rows if r[2] != 'confirmed']}


def init_id_of(root):
    try:
        m = json.loads((Path(root) / PROD['init_marker'][0]).read_text(encoding='utf-8'))
        return m.get('init_id') if isinstance(m, dict) else None
    except (OSError, ValueError):
        return None


def check(root=DEFAULT_ROOT, pins=None, init_id=PROD_INIT_ID, legacy_sha=LEGACY_ACTIVATION_SHA):
    """Pure read. Returns report with 'blockers', 'planned' activation and 'binding_sha256'."""
    root = Path(root).resolve()
    pins = dict(PROD, **(pins or {}))
    blockers, actual = [], {}
    for k, (rel, want) in sorted(pins.items()):
        actual[k] = sha(root / rel)
        if actual[k] is None:
            blockers.append('missing:' + rel)
        elif want is not None and actual[k] != want:
            blockers.append('sha_mismatch:%s:%s' % (k, rel))
    man = None
    try:
        man = json.loads((root / pins['source_manifest'][0]).read_text(encoding='utf-8'))['candidate']
    except (OSError, ValueError, KeyError, TypeError):
        blockers.append('source_manifest_unreadable')
    stage_candidate = {f: sha(root / STAGE_REL / 'candidate' / f) for f in FILES}
    for k, f in CANDIDATE_KEYS.items():
        if man is not None and (man.get(f) != pins[k][1] or stage_candidate[f] != pins[k][1]):
            blockers.append('candidate_manifest_pin_disagree:' + f)
        if actual[k] != pins[k][1]:
            blockers.append('release_not_applied:' + f)            # ROOT must already hold the released candidate
    got_init = init_id_of(root)
    if got_init != init_id:
        blockers.append('init_id_changed')
    try:
        ledger = ledger_view(root)
        if ledger['unresolved']:
            blockers.append('ledger_unresolved_nonempty')
        if int(ledger['remaining_wei']) < 0 or int(ledger['remaining_wei']) + int(ledger['spent_wei']) != CAP_WEI:
            blockers.append('lifetime_cap_inconsistent')
    except (sqlite3.Error, OSError, ValueError) as e:
        ledger = {'error': type(e).__name__}
        blockers.append('ledger_unreadable')
    owner = None
    try:
        owner = json.loads((root / OWNER_REL).read_text(encoding='utf-8'))
        if type(owner.get('additional_lifetime_cap_tokrw')) is not int or owner['additional_lifetime_cap_tokrw'] * 10 ** 18 != CAP_WEI:
            blockers.append('owner_lifetime_cap_not_100')
    except (OSError, ValueError, AttributeError):
        blockers.append('owner_approval_unreadable')
    act_path = root / ACTIVATION_REL
    prev_raw = act_path.read_bytes() if act_path.is_file() else None
    prev = None
    try:
        prev = json.loads(prev_raw.decode('utf-8')) if prev_raw else None
    except ValueError:
        pass
    if not isinstance(prev, dict):
        blockers.append('previous_activation_unreadable')
        prev = {}
    planned = {k: prev.get(k) for k in ('schema', 'mandate_id', 'accepted', 'guard_sha256', 'runtime_sha256',
                                        'b1_sha256', 'executor_logic_sha256', 'init_id')}
    if prev.get('init_id') != init_id or prev.get('accepted') is not True or prev.get('guard_sha256') != pins['guard'][1] \
            or prev.get('b1_sha256') != pins['b1'][1] or prev.get('executor_logic_sha256') != [pins['native'][1]]:
        blockers.append('previous_activation_not_same_mandate_init_guard_native')
    planned.update({
        'runtime_sha256': actual['runtime'],
        'demand_facts_sha256': actual['demand_facts'],
        'market_runtime_sha256': actual['market'],
        'conditional_sha256': actual['helper'],
        'conditional_logic_sha256': [actual['wrapper_logic']],
        'conditional_permission_sha256': actual['wrapper_permission'],
        'executor_archive_logic_sha256': actual['archive'],
        'source_manifest_sha256': actual['source_manifest'],
        'previous_activation_sha256': sha_bytes(prev_raw) if prev_raw else None,
        'producer': STAGE_REL + '/migration/migrate_activation.py',
    })
    prev_sha = sha_bytes(prev_raw) if prev_raw else None
    already = prev_raw is not None and prev.get('producer') == planned['producer'] and \
        all(prev.get(k) == v for k, v in planned.items() if k != 'previous_activation_sha256')
    if already:
        planned = prev
        blockers = [b for b in blockers if b != 'previous_activation_not_same_mandate_init_guard_native']
    elif prev_sha != legacy_sha:
        blockers.append('previous_activation_not_pinned_legacy')
    planned_raw = activation_bytes(planned)
    binding = {'sources': actual, 'init_id': got_init, 'ledger': ledger, 'previous_activation_sha256': prev_sha,
               'planned_activation_sha256': sha_bytes(planned_raw)}
    return {'root': str(root), 'blockers': blockers, 'already_migrated': already, 'binding': binding,
            'binding_sha256': sha_bytes(canon(binding)), 'planned': planned,
            'planned_activation_sha256': sha_bytes(planned_raw)}


def write_new(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o644)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


def approval_obj(rep, accepted):
    return {'schema': APPROVAL_SCHEMA, 'accepted': accepted, 'binding_sha256': rep['binding_sha256'],
            'planned_activation_sha256': rep['planned_activation_sha256'],
            'previous_activation_sha256': rep['binding']['previous_activation_sha256'],
            'init_id': rep['binding']['init_id']}


def runtime_probe(root):
    """Clean subprocess: the RELEASED root runtime's own load_activation + status (no cached modules)."""
    code = ('import json,sys;sys.path[:0]=[sys.argv[1]];import recurring_trade_runtime as rt;'
            'a=rt.load_activation(sys.argv[1]);s=rt.status(sys.argv[1]);'
            'print(json.dumps({"runtime_file":rt.__file__,"loader_ok":a is not None,"activated":s["activated"],'
            '"remaining_wei":s.get("remaining_wei"),"unresolved":s.get("unresolved"),"ledger_error":s.get("ledger_error")}))')
    p = subprocess.run([sys.executable, '-I', '-c', code, str(root)], cwd=str(root), capture_output=True, text=True,
                       encoding='utf-8', timeout=120)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {'loader_ok': False, 'error': (p.stderr or '')[-400:]}


def actor_reload_blocker(root, attest_no_live_actor):
    """The live actor caches the OLD runtime; it must have been (re)started after the release copy."""
    if attest_no_live_actor:
        return None
    try:
        at = json.loads((root / GATE_MARKER_REL).read_text(encoding='utf-8'))['at']
    except (OSError, ValueError, KeyError, TypeError):
        return 'gate_marker_unreadable_actor_state_unknown'
    released = max(os.path.getmtime(root / f) for f in FILES)
    return None if at > released else 'live_actor_started_before_release_reload_required'


def apply(root, approval_path, attest_no_live_actor=False, **kw):
    root = Path(root).resolve()
    rep = check(root, **kw)
    try:
        ap = json.loads(Path(approval_path).read_bytes().decode('utf-8'))
    except (OSError, ValueError, TypeError):
        return 3, {'refused': 'approval_unreadable'}
    if not isinstance(ap, dict) or ap.get('accepted') is not True:
        return 3, {'refused': 'approval_not_accepted_true'}
    if ap != approval_obj(rep, True):
        return 3, {'refused': 'approval_binding_mismatch', 'want': approval_obj(rep, True), 'got': ap}
    if rep['blockers']:
        return 3, {'refused': 'blocked', 'blockers': rep['blockers']}
    if rep['already_migrated']:
        return 0, {'already_migrated': True, 'activation_sha256': rep['planned_activation_sha256']}
    rb = actor_reload_blocker(root, attest_no_live_actor)
    if rb:
        return 3, {'refused': rb}
    act = root / ACTIVATION_REL
    prev_raw = act.read_bytes()
    new_raw = activation_bytes(rep['planned'])
    tmp = act.with_name(act.name + '.migrate.%d' % os.getpid())
    write_new(tmp, new_raw)
    os.replace(tmp, act)
    post = {'activation_sha256': sha(act), 'sources_after': {k: sha(root / rel) for k, (rel, _) in PROD.items()},
            'init_id_after': init_id_of(root), 'probe': runtime_probe(root)}
    ok = (post['activation_sha256'] == rep['planned_activation_sha256'] and post['sources_after'] == rep['binding']['sources']
          and post['init_id_after'] == rep['binding']['init_id'] and post['probe'].get('loader_ok') is True
          and post['probe'].get('activated') is True and post['probe'].get('unresolved') == rep['binding']['ledger']['unresolved']
          and post['probe'].get('remaining_wei') == rep['binding']['ledger']['remaining_wei'])
    if not ok:
        write_new(tmp, prev_raw)
        os.replace(tmp, act)
        return 4, {'rolled_back': True, 'restored_sha256': sha(act), 'post': post}
    receipt = {'at': time.time(), 'binding_sha256': rep['binding_sha256'], 'binding': rep['binding'],
               'approval_sha256': sha(approval_path), 'post': post, 'run_pin_written': False}
    write_new(root / STAGE_REL / 'migration' / 'receipts' / ('APPLIED-%d.json' % time.time_ns()),
              json.dumps(receipt, indent=1).encode('utf-8'))
    return 0, {'applied': True, **receipt}


def run_pin_obj(logic, accepted):
    return {'accepted': accepted, 'tool': ALLOWED, 'marker': MARKER, 'logic_sha256': logic}


def run_pin_approve(root, confirm, **kw):
    """PARENT final approval only. Requires migration already applied and exact installed wrapper bytes."""
    root = Path(root).resolve()
    rep = check(root, **kw)
    logic = sha(root / PROD['wrapper_logic'][0])
    if confirm != PROD['wrapper_logic'][1] or logic != confirm:
        return 3, {'refused': 'confirm_not_exact_installed_wrapper_logic'}
    if not rep['already_migrated'] or rep['blockers']:
        return 3, {'refused': 'activation_not_migrated', 'blockers': rep['blockers']}
    try:
        write_new(root / RUN_PIN_REL, canon(run_pin_obj(logic, True)))
    except FileExistsError:
        return 3, {'refused': 'run_pin_exists'}
    return 0, {'run_pin': str(root / RUN_PIN_REL), 'logic_sha256': logic}


def release_apply(root, approval_path, runner=None):
    """Wraps the existing apply_release.py (whose schema has no 'accepted'): accepted!=true refused HERE."""
    root = Path(root).resolve()
    try:
        ap = json.loads(Path(approval_path).read_bytes().decode('utf-8'))
    except (OSError, ValueError):
        return 3, {'refused': 'release_approval_unreadable'}
    if not isinstance(ap, dict) or ap.get('accepted') is not True:
        return 3, {'refused': 'release_approval_not_accepted_true'}
    argv = runner or [sys.executable, '-I', str(root / STAGE_REL / 'apply_release.py')]
    p = subprocess.run(argv + ['--apply', '--approval', str(approval_path)], cwd=str(root), capture_output=True,
                       text=True, encoding='utf-8', timeout=300)
    return p.returncode, {'argv': argv, 'stdout': p.stdout[-4000:], 'stderr': p.stderr[-2000:]}


def status(root):
    root = Path(root).resolve()
    rep = check(root)
    pin = None
    try:
        a = json.loads((root / RUN_PIN_REL).read_text(encoding='utf-8'))
        ok = a.get('accepted') is True and a.get('tool') == ALLOWED and a.get('marker') == MARKER
        pin = {'present': True, 'contract_ok': ok, 'logic_sha256': a.get('logic_sha256')}
    except (OSError, ValueError, AttributeError):
        pin = {'present': False}
    return {'activation_sha256': sha(root / ACTIVATION_REL), 'already_migrated': rep['already_migrated'],
            'blockers': rep['blockers'], 'probe': runtime_probe(root), 'run_pin': pin}


def _arg(argv, name):
    i = argv.index(name)
    return argv[i + 1]


def main(argv):
    root = Path(_arg(argv, '--root')) if '--root' in argv else DEFAULT_ROOT
    out = lambda o: print(json.dumps(o, indent=1, default=str))
    if 'status' in argv:
        out(status(root))
        return 0
    if 'approval-template' in argv or 'approve' in argv:
        rep = check(root)
        if 'approve' in argv and (rep['blockers'] or _arg(argv, '--confirm') != rep['binding_sha256']):
            out({'refused': 'confirm_mismatch_or_blocked', 'blockers': rep['blockers'], 'binding_sha256': rep['binding_sha256']})
            return 3
        write_new(Path(_arg(argv, '--out')), json.dumps(approval_obj(rep, 'approve' in argv), indent=1).encode('utf-8'))
        out({'written': _arg(argv, '--out'), 'accepted': 'approve' in argv, 'binding_sha256': rep['binding_sha256']})
        return 0
    if 'run-pin-template' in argv:
        write_new(Path(_arg(argv, '--out')), canon(run_pin_obj(PROD['wrapper_logic'][1], False)))
        return 0
    if 'run-pin-approve' in argv:
        rc, o = run_pin_approve(root, _arg(argv, '--confirm'))
        out(o)
        return rc
    if 'release-apply' in argv:
        rc, o = release_apply(root, _arg(argv, '--approval'))
        out(o)
        return rc
    if '--apply' in argv:
        if '--approval' not in argv:
            out({'refused': '--approval required'})
            return 3
        rc, o = apply(root, _arg(argv, '--approval'), '--attest-no-live-actor' in argv)
        out(o)
        return rc
    rep = check(root)
    out(rep)
    return 0 if not rep['blockers'] else 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
