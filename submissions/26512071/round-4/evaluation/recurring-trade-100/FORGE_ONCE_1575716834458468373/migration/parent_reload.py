"""PARENT-ONLY final activation reload bridge (author never executes it).

  parent_reload.py [--root R] [drycheck]                 default; READ-ONLY. exit 0 = reloadable, 2 = blocked
  parent_reload.py approve --confirm BINDING --out P     writes accepted:true approval bound to the drycheck (O_EXCL)
  parent_reload.py apply --approval P --migration-approval M
                                                         verify BOTH approvals (before any kill) -> stop exact owned
                                                         actor tree -> verified absence -> migrate_activation apply
                                                         (--attest-no-live-actor) -> start SAME run_gated.cmd ONCE
                                                         -> actor readback (fresh gate_marker + process) + status

Why: candidate RecurringSigner.__new__ selects the route at construction; with no activation it constructs the
demand_pilot fallback and the actor caches it. So the actor must be STOPPED while the activation is written and
started exactly once afterwards. Order: release -> STOP old actor -> migrate with verified absence -> ONE start of the
SAME command -> readback -> parent run pin. There is NO reload before the migration.

Checks the CURRENT actor (exact tokens `python.exe -s -u <TASK>/launch_gated.py --run`, pid 43704 birth
1795753323.085732), same tunnel pid 51876, no forge_runner workers, no gate leases, no unresolved ledger rows, run pin
ABSENT, live gate COMPLETED with cap 1, all bridge source hashes present. No generation install, no forge, no model
call, no gate/cap reset. All OS/process access is injectable (Deps).

RELOADED requires an ACTUAL new actor: fresh gate_marker.json (at > reload start, exact marker, all five checks true)
whose pid is alive, born after the reload start, child of the started cmd, with the exact launch_gated command; same
tunnel identity; gate still COMPLETED cap 1; run pin absent; released loader reports loader_ok and activated. The
marker's signer_class is the class-factory qualname, not the constructed object, so it is recorded but never used to
claim that the conditional signer route is active.
"""
import hashlib
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
sys.path.insert(0, str(HERE))
import migrate_activation as mig  # noqa: E402

ACTOR_PID, ACTOR_BIRTH = 43704, 1795753323.085732
LAUNCH_REL = mig.STAGE_REL + '/launch_gated.py'
ACTOR_ARGS = ('-s', '-u')
TUNNEL_PID = 51876
RUN_GATED_REL = mig.STAGE_REL + '/run_gated.cmd'
TUNNEL_REL = 'evaluation/public-recovery-claude/tunnel.json'
GATE_LIVE_REL = mig.STAGE_REL + '/gate_state/live'
RECEIPTS_REL = mig.STAGE_REL + '/migration/receipts'
SCHEMA = 'recurring-final-activation-reload-approval-v1'
MARKER_CHECKS = ('toolbox_is_desk', 'toolbox_subclasses_sdk', 'signer_installed', 'utf8_runner_installed',
                 'forge_defined_only_on_sdk')
SOURCES = (mig.STAGE_REL + '/migration/parent_reload.py', mig.STAGE_REL + '/migration/migrate_activation.py',
           RUN_GATED_REL, LAUNCH_REL)
BIRTH_TOL = 0.01
READBACK_TRIES, READBACK_SLEEP = 6, 10


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':')).encode('utf-8')


def _norm(p):
    return os.path.normcase(os.path.normpath(p.strip('"').replace('/', os.sep).replace('\\', os.sep)))


def actor_cmd_ok(cmd, root):
    """Exact parsed tokens: <...>python.exe -s -u <exact TASK launch_gated.py> --run (quotes/slashes normalised)."""
    try:
        tok = [t.strip('"') for t in shlex.split(cmd or '', posix=False)]
    except ValueError:
        return False
    if len(tok) != 5 or _norm(tok[0]).rsplit(os.sep, 1)[-1] != 'python.exe' or tuple(tok[1:3]) != ACTOR_ARGS \
            or tok[4] != '--run':
        return False
    script = tok[3] if os.path.isabs(tok[3].replace('/', os.sep)) else os.path.join(str(root), tok[3])
    return _norm(script) == _norm(str(Path(root) / LAUNCH_REL))


class Deps:
    """Real OS access, reusing parent_restart's read-only helpers. Tests replace every method."""

    def _pr(self):
        sys.path.insert(0, str(TASK))
        import parent_restart
        return parent_restart

    def processes(self):
        return self._pr().processes()

    def unresolved(self):
        return self._pr().unresolved_state()

    def gate_status(self):
        sys.path.insert(0, str(TASK))
        import forge_gate
        return forge_gate.Gate(forge_gate.LIVE).status()

    def marker(self, root):
        try:
            return json.loads((Path(root) / mig.GATE_MARKER_REL).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None

    def now(self):
        return time.time()

    def kill(self, pid):
        return subprocess.run(['taskkill', '/F', '/PID', str(pid)], capture_output=True).returncode

    def start(self, root):
        cmd = Path(root) / RUN_GATED_REL
        p = subprocess.Popen(['cmd.exe', '/c', str(cmd)], cwd=str(root), env=self._pr().clean_env(),
                             creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
        return p.pid

    def sleep(self, s):
        time.sleep(s)


def owned_tree(procs, pid):
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        if p in procs:
            out.append(procs[p])
            todo += [c['pid'] for c in procs.values() if c['ppid'] == p and c['birth'] >= procs[p]['birth']]
    return out


def _tunnel_same(procs, tun_rec):
    tun = procs.get(TUNNEL_PID)
    return bool(tun) and tun_rec.get('pid') == TUNNEL_PID and abs(tun['birth'] - tun_rec.get('birth', -1)) <= BIRTH_TOL \
        and tun.get('cmd') == tun_rec.get('cmdline')


def drycheck(root, deps):
    root = Path(root).resolve()
    stop, procs = [], deps.processes()
    actor = procs.get(ACTOR_PID)
    if not actor or abs(actor['birth'] - ACTOR_BIRTH) > BIRTH_TOL or not actor_cmd_ok(actor.get('cmd'), root):
        stop.append('actor_identity_mismatch')
    tree = owned_tree(procs, ACTOR_PID) if actor else []
    try:
        tun_rec = json.loads((root / TUNNEL_REL).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        tun_rec = {}
    if not _tunnel_same(procs, tun_rec):
        stop.append('tunnel_identity_mismatch')
    if any(t['pid'] == TUNNEL_PID for t in tree):
        stop.append('tunnel_inside_owned_tree')
    if [p for p in procs.values() if 'forge_runner' in (p.get('cmd') or '')]:
        stop.append('active_workers')
    live = root / GATE_LIVE_REL
    if live.is_dir() and [f.name for f in live.iterdir() if 'lease' in f.name.lower()]:
        stop.append('gate_lease_present')
    unres = deps.unresolved()
    if unres.get('unresolved') or unres.get('stop'):
        stop.append('unresolved_ledger')
    if (root / mig.RUN_PIN_REL).exists():
        stop.append('run_pin_present')
    gs = deps.gate_status() or {}
    if gs.get('state') != 'COMPLETED' or gs.get('cap', 1) != 1:
        stop.append('gate_not_completed_cap1')
    mrep = mig.check(root)
    if mrep['already_migrated']:
        stop.append('activation_already_migrated')
    elif mrep['blockers']:
        stop.append('migration_blocked')
    sources = {r: mig.sha(root / r) for r in SOURCES}
    if any(v is None for v in sources.values()):
        stop.append('source_hash_missing')                # fail closed: an unhashable source is never approvable
    init_id, ledger = mig.init_id_of(root), mig.ledger_view(root)
    if not init_id or not isinstance(ledger, dict):
        stop.append('init_or_ledger_unbound')
    binding = {'sources': sources, 'actor': {'pid': ACTOR_PID, 'birth': ACTOR_BIRTH},
               'tree': sorted([t['pid'], round(t['birth'], 4)] for t in tree),
               'tunnel': {'pid': TUNNEL_PID, 'birth': tun_rec.get('birth')},
               'init_id': init_id, 'ledger': ledger,
               'migration_binding_sha256': mrep['binding_sha256']}
    return {'mode': 'drycheck', 'blockers': stop, 'binding': binding,
            'binding_sha256': hashlib.sha256(canon(binding)).hexdigest(), 'gate': gs,
            'migration_blockers': mrep['blockers'], 'owned_tree': tree, 'tunnel_record': tun_rec, 'mrep': mrep}


def approval_obj(rep):
    return {'schema': SCHEMA, 'accepted': True, 'binding_sha256': rep['binding_sha256'], 'binding': rep['binding']}


def _read_json(p):
    try:
        raw = Path(p).read_bytes()
        return json.loads(raw.decode('utf-8')), hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError, TypeError):
        return None, None


def actor_readback(root, deps, t_start, start_pid, rep):
    """Proof of an ACTUAL running new actor (loader readback alone is never actor proof)."""
    procs, marker = deps.processes(), deps.marker(root) or {}
    checks = marker.get('checks') if isinstance(marker.get('checks'), dict) else {}
    new = procs.get(marker.get('pid'))
    matching = [p for p in procs.values() if actor_cmd_ok(p.get('cmd'), root)]
    matching_pids = {p['pid'] for p in matching}
    actors = [p for p in matching
              if not any(d['pid'] != p['pid'] and d['pid'] in matching_pids
                         for d in owned_tree(procs, p['pid']))]
    gs = deps.gate_status() or {}
    st = mig.status(root)
    probe = st.get('probe') or {}
    v = {'marker_exact': marker.get('marker') == mig.MARKER,
         'marker_checks_all_true': set(checks) == set(MARKER_CHECKS) and all(checks[k] is True for k in MARKER_CHECKS),
         'marker_after_start': isinstance(marker.get('at'), (int, float)) and marker['at'] > t_start,
         'pid_alive_new_birth': bool(new) and new['birth'] > t_start and marker.get('pid') != ACTOR_PID,
         # verified descendant (a venv launcher inserts a redirector python between cmd.exe and the actor);
         # owned_tree only follows ppid links with non-decreasing birth, so pid reuse cannot fake membership
         'pid_descendant_of_started_cmd': bool(new) and start_pid in procs and new['pid'] != start_pid
             and new['pid'] in {t['pid'] for t in owned_tree(procs, start_pid)},
         'actor_cmd_exact': bool(new) and actor_cmd_ok(new.get('cmd'), root),
         'exactly_one_actor': len(actors) == 1 and bool(new) and actors[0]['pid'] == new['pid'],
         'tunnel_same': _tunnel_same(procs, rep['tunnel_record']),
         'gate_completed_cap1': gs.get('state') == 'COMPLETED' and gs.get('cap', 1) == 1,
         'run_pin_absent': not (Path(root) / mig.RUN_PIN_REL).exists() and not (st.get('run_pin') or {}).get('present'),
         'migrated': st.get('already_migrated') is True,
         'loader_ok': probe.get('loader_ok') is True,
         'activated': probe.get('activated') is True}
    return v, {'marker_pid': marker.get('pid'), 'marker_at': marker.get('at'), 'new_actor': new,
               'signer_class_factory_qualname_only': marker.get('signer_class'), 'gate': gs, 'status': st}


def apply(root, approval_path, migration_approval, deps):
    root = Path(root).resolve()
    rep = drycheck(root, deps)
    ap, ap_sha = _read_json(approval_path)
    if ap is None:
        return 3, {'refused': 'approval_unreadable'}
    if not isinstance(ap, dict) or ap.get('accepted') is not True:
        return 3, {'refused': 'approval_not_accepted_true'}
    if json.loads(canon(ap)) != json.loads(canon(approval_obj(rep))):
        return 3, {'refused': 'approval_binding_mismatch', 'blockers': rep['blockers']}
    if rep['blockers']:
        return 3, {'refused': 'blocked', 'blockers': rep['blockers']}
    # the migration approval must be exactly the current mig.approval_obj BEFORE anything is stopped
    map_, map_sha = _read_json(migration_approval)
    if map_ is None:
        return 3, {'refused': 'migration_approval_unreadable', 'kills': 0}
    if map_ != mig.approval_obj(rep['mrep'], True):
        return 3, {'refused': 'migration_approval_mismatch', 'kills': 0}
    rdir = root / RECEIPTS_REL
    rdir.mkdir(parents=True, exist_ok=True)
    consumed = rdir / ('RELOAD-CONSUMED-%s.json' % rep['binding_sha256'][:16])
    try:
        mig.write_new(consumed, canon({'binding_sha256': rep['binding_sha256'], 'at': time.time()}))
    except FileExistsError:
        return 3, {'refused': 'approval_already_consumed'}
    rec = {'binding_sha256': rep['binding_sha256'], 'approval_sha256': ap_sha, 'migration_approval_sha256': map_sha,
           'tree': rep['owned_tree']}
    # stop exactly the owned tree (deepest first), re-verifying pid+birth+cmd immediately before each kill
    now = deps.processes()
    for t in reversed(rep['owned_tree']):
        cur = now.get(t['pid'])
        if not cur or abs(cur['birth'] - t['birth']) > BIRTH_TOL or cur.get('cmd') != t.get('cmd'):
            continue
        rec.setdefault('kill', []).append({'pid': t['pid'], 'rc': deps.kill(t['pid'])})
    deps.sleep(2)
    after = deps.processes()
    rec['alive_after_stop'] = [t['pid'] for t in rep['owned_tree']
                               if t['pid'] in after and abs(after[t['pid']]['birth'] - t['birth']) <= BIRTH_TOL]
    rec['other_actor_after_stop'] = [p['pid'] for p in after.values() if actor_cmd_ok(p.get('cmd'), root)]
    rec['tunnel_same_after_stop'] = _tunnel_same(after, rep['tunnel_record'])
    if rec['alive_after_stop'] or rec['other_actor_after_stop'] or not rec['tunnel_same_after_stop']:
        rec['result'] = 'STOP_INCOMPLETE_NOT_MIGRATED_NOT_STARTED'
        return 4, _receipt(rdir, rec)
    # actor verified absent: the attestation is backed by the stop just performed
    mrc, mout = mig.apply(root, migration_approval, attest_no_live_actor=True)
    rec['migration'] = {'rc': mrc, 'out': mout}
    if mrc != 0:
        rec['result'] = 'MIGRATION_FAILED_ACTOR_STOPPED_NOT_STARTED'
        return 4, _receipt(rdir, rec)
    rec['reload_start_at'] = t_start = deps.now()
    rec['start_pid'] = deps.start(root)                 # ONE start of the SAME run_gated.cmd
    for _ in range(READBACK_TRIES):                     # readback only; never a second start
        deps.sleep(READBACK_SLEEP)
        rec['verify'], rec['readback'] = actor_readback(root, deps, t_start, rec['start_pid'], rep)
        if all(rec['verify'].values()):
            break
    rec['signer_route_claim'] = 'not_established_by_marker_signer_class'
    rec['result'] = 'RELOADED' if all(rec['verify'].values()) else 'RELOADED_ACTOR_UNVERIFIED'
    return (0 if rec['result'] == 'RELOADED' else 5), _receipt(rdir, rec)


def _receipt(rdir, rec):
    p = rdir / ('RELOAD-%d.json' % time.time_ns())
    mig.write_new(p, json.dumps(rec, indent=1, default=str).encode('utf-8'))
    rec['receipt'] = str(p)
    return rec


def main(argv, deps=None):
    deps = deps or Deps()
    root = Path(mig._arg(argv, '--root')) if '--root' in argv else mig.DEFAULT_ROOT
    out = lambda o: print(json.dumps(o, indent=1, default=str))
    if 'approve' in argv:
        rep = drycheck(root, deps)
        if rep['blockers'] or mig._arg(argv, '--confirm') != rep['binding_sha256']:
            out({'refused': 'confirm_mismatch_or_blocked', 'blockers': rep['blockers'], 'binding_sha256': rep['binding_sha256']})
            return 3
        mig.write_new(Path(mig._arg(argv, '--out')), json.dumps(approval_obj(rep), indent=1).encode('utf-8'))
        out({'written': mig._arg(argv, '--out'), 'binding_sha256': rep['binding_sha256']})
        return 0
    if 'apply' in argv:
        if '--approval' not in argv or '--migration-approval' not in argv:
            out({'refused': '--approval and --migration-approval required'})
            return 3
        rc, o = apply(root, mig._arg(argv, '--approval'), mig._arg(argv, '--migration-approval'), deps)
        out(o)
        return rc
    rep = drycheck(root, deps)
    out(rep)
    return 0 if not rep['blockers'] else 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
