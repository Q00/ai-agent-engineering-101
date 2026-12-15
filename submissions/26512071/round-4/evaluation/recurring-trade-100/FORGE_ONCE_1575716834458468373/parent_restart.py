r"""PARENT-ONLY actor replacement for gate activation (ONE replacement authorized by the user). Author never runs
check/readiness/replace/readback/restore against the live actor.

  parent_restart.py preflight                 clean-env imports + hook validation (launch_gated --preflight) + offline
                                              gate suite; receipt logs/preflight-<id>.json. No live contact.
  parent_restart.py check                     READ-ONLY: old generation pid+birth+cmdline, owned actor tree, listeners,
                                              tunnel pid+birth+cmdline+connector hostname, active workers (forge_runner
                                              children = only holders of signer caps), lease, unresolved restock intents.
  parent_restart.py readiness                 check + latest preflight ok with identical source hashes -> GO/STOP.
  parent_restart.py replace PID BIRTH         readiness again; PID/BIRTH must equal the check values; snapshots old
                                              generation.json + runtime-restored.log + runtime.log; kills ONLY the
                                              verified owned tree; spawns TASK/run_gated.cmd; waits for gate marker;
                                              readback. Refuses a second replacement (O_EXCL logs/REPLACED.json).
  parent_restart.py readback                  read-only: new generation, gate marker classes, local/public card,
                                              app auth gate (no key), tunnel unchanged, live gate status.
  parent_restart.py restore-old               only if nothing listens on 18940: spawn the old run_runtime.cmd.

Exact invocation (cwd = ROOT; project .venv is 3.12.10; -I = no PYTHONPATH/user site/script-dir imports, the module
bootstraps KIT/ROOT/NET/TASK itself; PowerShell is called by absolute path so a System32-only PATH works):
  ROOT\.venv\Scripts\python.exe -I TASK\parent_restart.py check|preflight|readiness|replace PID BIRTH|readback
"""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

TASK = Path(__file__).resolve().parent
ROOT = TASK.parents[2]
KIT = ROOT.parents[2] / 'scripts/round4'
PY = ROOT / '.venv/Scripts/python.exe'
GEN_DIR = ROOT / 'evaluation/forum-engagement-claude'
GEN = GEN_DIR / 'generation.json'
OLD_CMD = GEN_DIR / 'run_runtime.cmd'
RESTORED_LOG = ROOT / 'evaluation/market-pricing-claude/runtime-restored.log'
NET = ROOT / 'evaluation/public-recovery-claude'
TUNNEL = NET / 'tunnel.json'
NEW_CMD = TASK / 'run_gated.cmd'
LOGS = TASK / 'logs'
RID = '%d' % time.time_ns()
SRC = [TASK / 'forge_gate.py', TASK / 'launch_gated.py', NEW_CMD, GEN_DIR / 'activate.py', ROOT / 'market_runtime.py',
       ROOT / 'forge_utf8_runtime.py', KIT / 'agent_kit.py', PY]
PS = Path(os.environ.get('SYSTEMROOT', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'  # absolute: clean PATH
for _p in (KIT, ROOT, NET, TASK):              # bootstrap: works under `python -I` (no PYTHONPATH, no script-dir import)
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import transport  # noqa: E402
import forge_gate  # noqa: E402


def sha(p):
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


def save(name, rec):
    LOGS.mkdir(exist_ok=True)
    p = LOGS / ('%s-%s.json' % (name, RID))
    p.write_text(json.dumps(rec, indent=1, default=str), encoding='utf-8')
    print(json.dumps(rec, indent=1, default=str))
    return p


def clean_env():
    e = {k: os.environ[k] for k in ('SYSTEMROOT', 'WINDIR', 'COMSPEC', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'HOMEDRIVE',
                                    'HOMEPATH', 'USERNAME') if k in os.environ}
    e.update(PATH=os.environ.get('SYSTEMROOT', r'C:\Windows') + r'\system32', TEMP=str(TASK / 'tmp'), TMP=str(TASK / 'tmp'),
             PYTHONPATH=str(ROOT) + os.pathsep + str(KIT), PYTHONNOUSERSITE='1', PYTHONUTF8='1', PYTHONUNBUFFERED='1')
    return e


def processes():
    ps = ("Get-CimInstance Win32_Process | ForEach-Object { [pscustomobject]@{pid=$_.ProcessId; ppid=$_.ParentProcessId;"
          "birth=[Math]::Round(($_.CreationDate.ToUniversalTime()-[datetime]'1970-01-01').TotalSeconds,4); cmd=$_.CommandLine} }"
          " | ConvertTo-Json -Compress")
    out = subprocess.run([str(PS), '-NoProfile', '-Command', ps], capture_output=True, text=True, encoding='utf-8')
    return {p['pid']: p for p in json.loads(out.stdout)}


def listeners(ports=(18940, 18840)):
    ps = ("Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { @(%s) -contains $_.LocalPort }"
          " | Select-Object LocalAddress,LocalPort,OwningProcess | ConvertTo-Json -Compress" % ','.join(map(str, ports)))
    out = subprocess.run([str(PS), '-NoProfile', '-Command', ps], capture_output=True, text=True).stdout.strip()
    rows = json.loads(out) if out else []
    return rows if isinstance(rows, list) else [rows]


def descendants(procs, pid):
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        kids = [c for c in procs.values() if c['ppid'] == p and c['birth'] >= procs.get(p, {'birth': 0})['birth']]
        out += kids
        todo += [c['pid'] for c in kids]
    return out


REQUIRED_LEDGERS = ('recurring_trade_100_v1.sqlite3', 'demand_led_small_lot_50_v1.sqlite3')


def ledger_unresolved(path):
    """intents without a 'confirmed' outcome (same rule as RecurringLedger.state/_admit). Read-only URI; ledgers without
    an outcomes table (older consumed guards) are reported, never classified as unresolved."""
    con = sqlite3.connect('file:%s?mode=ro' % Path(path).as_posix(), uri=True)
    try:
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        rec = {'tables': sorted(tables), 'intents': con.execute('select count(*) from intents').fetchone()[0]
               if 'intents' in tables else None}
        if {'intents', 'outcomes'} <= tables:
            rec['unresolved_intent_ids'] = [r[0] for r in con.execute(
                "select i.id from intents i left join outcomes o on o.intent_id=i.id "
                "where o.status is null or o.status != 'confirmed'")]
        return rec
    finally:
        con.close()


def unresolved_state():
    """Fail closed: the ACTUAL ledger path comes from the guard's own constructor (ROOT/.kit/<DB_NAME>); a missing
    recurring or demand ledger, an unreadable ledger, any lease file, an intent without result or an UNKNOWN-like
    result => unresolved."""
    import recurring_trade_guard as rg
    import recurring_trade_runtime as rt
    rec = {'lease_present': (ROOT / rt.LEASE).exists(), 'lease_used_present': (ROOT / rt.LEASE_USED).exists(), 'errors': []}
    d = ROOT / rg.PREINTENT_DIR
    intents = sorted(p.name for p in d.glob('restock_intent_*.json')) if d.is_dir() else []
    rec['intents_without_result'] = [n for n in intents if not (d / n.replace('restock_intent_', 'restock_result_')).exists()]
    rec['results'] = {}
    for p in sorted(d.glob('restock_result_*.json')) if d.is_dir() else []:
        try:
            st = str(json.loads(p.read_text(encoding='utf-8')).get('state'))
        except (OSError, ValueError, AttributeError) as e:
            st = 'UNREADABLE:' + type(e).__name__
        rec['results'][p.name] = st
    rec['results_unknown'] = [n for n, st in rec['results'].items() if 'UNKNOWN' in st.upper() or 'PENDING' in st.upper()
                              or st.startswith('UNREADABLE')]
    actual = rg.RecurringLedger(ROOT).path
    rec['recurring_ledger'] = str(actual)
    if actual.resolve() != (ROOT / '.kit' / rg.DB_NAME).resolve() or not actual.is_file():
        rec['errors'].append('recurring_ledger_missing_or_path_contract_changed')
    rec['ledgers'] = {}
    for db in sorted((ROOT / '.kit').glob('*.sqlite3')):
        try:
            rec['ledgers'][db.name] = ledger_unresolved(db)
        except sqlite3.Error as e:
            rec['errors'].append('ledger_unreadable:%s:%s' % (db.name, type(e).__name__))
    for name in REQUIRED_LEDGERS:
        if 'unresolved_intent_ids' not in rec['ledgers'].get(name, {}):
            rec['errors'].append('required_ledger_missing_or_without_outcomes:' + name)
    rec['ledger_unresolved'] = {n: v['unresolved_intent_ids'] for n, v in rec['ledgers'].items() if v.get('unresolved_intent_ids')}
    rec['unresolved'] = bool(rec['errors'] or rec['intents_without_result'] or rec['results_unknown'] or
                             rec['ledger_unresolved'] or rec['lease_present'] or rec['lease_used_present'])
    return rec


def check():
    procs, stop = processes(), []
    gen = json.loads(GEN.read_text(encoding='utf-8'))
    tun = json.loads(TUNNEL.read_text(encoding='utf-8'))
    rec = {'mode': 'check', 'at': time.time(), 'generation_sha256': sha(GEN), 'old': {'pid': gen['pid'], 'birth': gen['created']}}
    py = procs.get(gen['pid'])
    if not py or abs(py['birth'] - gen['created']) > 0.01 or 'forum-engagement-claude\\activate.py' not in (py['cmd'] or ''):
        stop.append('stale_or_unknown_generation_pid')
    tree = []
    if py:
        launcher = procs.get(py['ppid'])
        cmdp = procs.get(launcher['ppid']) if launcher else None
        if launcher and str(PY).lower() in (launcher['cmd'] or '').lower() and 'activate.py' in launcher['cmd']:
            tree.append(launcher)
            if launcher['birth'] > py['birth']:
                stop.append('launcher_born_after_generation')
        else:
            stop.append('unknown_launcher_ownership')
        if cmdp and 'run_runtime.cmd' in (cmdp['cmd'] or '') and 'forum-engagement-claude' in cmdp['cmd']:
            tree.insert(0, cmdp)
        rec['launcher_parent'] = cmdp and {'pid': cmdp['pid'], 'birth': cmdp['birth'], 'cmd': cmdp['cmd'],
                                           'owned': bool(tree) and tree[0] is cmdp}
        tree.append(py)
        kids = descendants(procs, py['pid'])
        rec['generation_children'] = kids
        if any('forge_runner' in (k['cmd'] or '') for k in kids):
            stop.append('active_tool_worker_holds_signer_cap')
        if any(k for k in kids):
            stop.append('generation_has_children_unknown_ownership')
        top = tree[0]['pid'] if tree else None
        extra = [d for d in descendants(procs, top) if d['pid'] not in {t['pid'] for t in tree}] if top else []
        if extra:
            stop.append('owned_tree_has_unexpected_descendants')
    rec['owned_tree'] = tree
    tp = procs.get(tun['pid'])
    rec['tunnel'] = {'pid': tun['pid'], 'birth': tun['birth'], 'public_url': tun['public_url'],
                     'live_birth': tp and tp['birth'], 'cmdline_equal': bool(tp) and tp['cmd'] == tun['cmdline']}
    if not tp or abs(tp['birth'] - tun['birth']) > 0.01 or not rec['tunnel']['cmdline_equal'] \
            or tun['pid'] != gen.get('tunnel_pid') or tun['public_url'] != gen.get('public_url'):
        stop.append('tunnel_identity_mismatch')
    if tp and tp['pid'] in {t['pid'] for t in tree}:
        stop.append('tunnel_inside_owned_tree')
    try:
        rec['tunnel']['connector'] = transport.connector(tun['metrics'])
        if rec['tunnel']['connector']['hostname'] != tun['public_url'].split('//', 1)[1]:
            stop.append('connector_hostname_mismatch')
    except Exception as e:
        stop.append('connector_unreadable:' + type(e).__name__)
    rec['listeners'] = listeners()
    if py and {l['OwningProcess'] for l in rec['listeners']} != {py['pid']}:
        stop.append('listeners_not_owned_by_generation')
    rec['unresolved'] = unresolved_state()
    if rec['unresolved']['unresolved']:
        stop.append('unresolved_signer_lease_or_intent')
    rec['restore_old_command'] = {'cmdline': 'cmd.exe /c "%s"' % OLD_CMD, 'sha256': sha(OLD_CMD), 'cwd': str(ROOT)}
    if not rec['restore_old_command']['sha256']:
        stop.append('old_restore_command_missing')
    rec['live_gate'] = forge_gate.Gate(forge_gate.LIVE).status()
    if rec['live_gate']['state'] != 'OPEN' or rec['live_gate']['run_accepted']:
        stop.append('live_gate_not_open_or_run_pin_present')
    rec['stop'] = stop
    rec['verdict'] = 'GO' if not stop else 'STOP'
    return rec


def preflight():
    env = clean_env()
    (TASK / 'tmp').mkdir(exist_ok=True)
    rec = {'mode': 'preflight', 'at': time.time(), 'sources': {str(p): sha(p) for p in SRC}, 'runs': []}
    for name, argv in (('launch_preflight', [str(PY), '-s', str(TASK / 'launch_gated.py'), '--preflight']),
                       ('gate_suite', [str(PY), '-s', str(TASK / 'tests/test_forge_gate.py')])):
        p = subprocess.run(argv, cwd=str(TASK), env=env, capture_output=True, text=True, encoding='utf-8', timeout=900)
        out = LOGS / ('%s-%s.txt' % (name, RID))
        LOGS.mkdir(exist_ok=True)
        out.write_text(p.stdout + '\n----stderr----\n' + p.stderr, encoding='utf-8')
        rec['runs'].append({'name': name, 'argv': argv, 'cwd': str(TASK), 'env_keys': sorted(env), 'pythonpath': env['PYTHONPATH'],
                            'returncode': p.returncode, 'output': str(out),
                            'summary': [l for l in p.stderr.splitlines() if l.startswith(('Ran ', 'OK', 'FAILED'))]})
    rec['ok'] = all(r['returncode'] == 0 for r in rec['runs'])
    save('preflight', rec)
    return 0 if rec['ok'] else 1


def latest(name):
    files = sorted(LOGS.glob(name + '-*.json'))
    return json.loads(files[-1].read_text(encoding='utf-8')) if files else None


def readiness():
    rec = check()
    rec['mode'] = 'readiness'
    pf = latest('preflight')
    if not pf or not pf.get('ok'):
        rec['stop'].append('no_successful_preflight')
    elif pf['sources'] != {str(p): sha(p) for p in SRC}:
        rec['stop'].append('sources_changed_since_preflight')
    if (LOGS / 'REPLACED.json').exists():
        rec['stop'].append('one_replacement_already_used')
    rec['verdict'] = 'GO' if not rec['stop'] else 'STOP'
    return rec


def http(url, timeout=15):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read(4000)
    except urllib.error.HTTPError as e:
        return e.code, b''
    except Exception as e:
        return None, type(e).__name__.encode()


def readback():
    gen = json.loads(GEN.read_text(encoding='utf-8'))
    tun = json.loads(TUNNEL.read_text(encoding='utf-8'))
    marker = json.loads((TASK / 'logs/gate_marker.json').read_text(encoding='utf-8')) if (TASK / 'logs/gate_marker.json').exists() else None
    tb, _ = transport.process_birth(tun['pid'])
    lc, lbody = http('http://127.0.0.1:18940/.well-known/agent-card.json')
    app_code, _ = http('http://127.0.0.1:18840/api/state')                     # no key: must be refused
    rec = {'mode': 'readback', 'at': time.time(), 'generation': {k: gen.get(k) for k in ('pid', 'created', 'signer_class', 'toolbox_class', 'public_url', 'tunnel_pid')},
           'generation_sha256': sha(GEN),
           'gate_marker': marker and {k: marker.get(k) for k in ('marker', 'pid', 'toolbox_class', 'toolbox_mro', 'signer_class', 'checks', 'gate_config_kind', 'env', 'gate_status')},
           'marker_pid_matches_generation': bool(marker) and marker.get('pid') == gen.get('pid'),
           'local_card_status': lc, 'public_card_equal_local': transport.public_ok(tun['public_url']),
           'app_without_key_status': app_code, 'app_authgate_refuses': app_code in (401, 403),
           'tunnel_same': tb is not None and abs(tb - tun['birth']) < 0.01, 'live_gate': forge_gate.Gate(forge_gate.LIVE).status(),
           'listeners': listeners()}
    rec['ok'] = bool(rec['marker_pid_matches_generation'] and lc == 200 and rec['public_card_equal_local'] and
                     rec['app_authgate_refuses'] and rec['tunnel_same'] and
                     rec['gate_marker']['signer_class'] == 'signer.<locals>.RecurringSigner' and
                     rec['gate_marker']['toolbox_class'].startswith('forge_gate.GatedToolbox(installed.<locals>.DeskToolbox'))
    return rec


def replace(pid, birth):
    rec = readiness()
    rec['mode'] = 'replace'
    if rec['old']['pid'] != pid or abs(rec['old']['birth'] - birth) > 0.01:
        rec['stop'].append('confirm_pid_birth_mismatch')
    if rec['stop']:
        rec['verdict'] = 'STOP'
        save('replace-refused', rec)
        return 2
    LOGS.mkdir(exist_ok=True)
    fd = os.open(str(LOGS / 'REPLACED.json'), os.O_CREAT | os.O_EXCL | os.O_WRONLY)  # one replacement only
    os.write(fd, json.dumps({'rid': RID, 'old': rec['old'], 'at': time.time()}).encode())
    os.close(fd)
    snap = TASK / 'snapshots' / RID
    snap.mkdir(parents=True)
    for p in (GEN, RESTORED_LOG, GEN_DIR / 'runtime.log'):
        if p.exists():
            shutil.copy2(p, snap / p.name)
    rec['snapshots'] = {p.name: sha(p) for p in snap.iterdir()}
    procs = processes()                                                           # re-verify immediately before kill
    for t in rec['owned_tree']:
        live = procs.get(t['pid'])
        if not live or abs(live['birth'] - t['birth']) > 0.01 or live['cmd'] != t['cmd']:
            rec['stop'].append('tree_changed_before_kill:%d' % t['pid'])
    if rec['stop']:
        save('replace-refused', rec)
        return 2
    rec['kill'] = [{'pid': t['pid'], 'rc': subprocess.run(['taskkill', '/F', '/PID', str(t['pid'])], capture_output=True).returncode}
                   for t in reversed(rec['owned_tree'])]
    time.sleep(3)
    after = processes()
    rec['old_alive'] = [t['pid'] for t in rec['owned_tree'] if t['pid'] in after and abs(after[t['pid']]['birth'] - t['birth']) < 0.01]
    tun = after.get(rec['tunnel']['pid'])
    rec['tunnel_same_after_kill'] = bool(tun) and abs(tun['birth'] - rec['tunnel']['birth']) < 0.01
    if rec['old_alive'] or not rec['tunnel_same_after_kill']:
        save('replace-failed', rec)
        return 3
    rec['spawn_pid'] = transport.spawn_detached('cmd.exe /c "%s"' % NEW_CMD, ROOT)
    deadline = time.time() + 240
    while time.time() < deadline:
        g = json.loads(GEN.read_text(encoding='utf-8')) if GEN.exists() else {}
        m = TASK / 'logs/gate_marker.json'
        if g.get('pid') not in (None, pid) and m.exists() and json.loads(m.read_text(encoding='utf-8')).get('pid') == g.get('pid'):
            break
        time.sleep(3)
    time.sleep(30)                                                                # normal startup: card, join, app
    rec['readback'] = readback()
    save('replace', rec)
    return 0 if rec['readback']['ok'] else 4


def restore_old():
    if listeners([18940]):
        save('restore-refused', {'reason': 'port 18940 still listening', 'listeners': listeners()})
        return 2
    rec = {'mode': 'restore-old', 'spawn_pid': transport.spawn_detached('cmd.exe /c "%s"' % OLD_CMD, ROOT)}
    save('restore-old', rec)
    return 0


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['preflight']:
        sys.exit(preflight())
    if a in (['check'], ['readiness']):
        r = check() if a == ['check'] else readiness()
        save(a[0], r)
        sys.exit(0 if r['verdict'] == 'GO' else 2)
    if len(a) == 3 and a[0] == 'replace':
        sys.exit(replace(int(a[1]), float(a[2])))
    if a == ['readback']:
        r = readback()
        save('readback', r)
        sys.exit(0 if r['ok'] else 4)
    if a == ['restore-old']:
        sys.exit(restore_old())
    sys.exit(__doc__)
