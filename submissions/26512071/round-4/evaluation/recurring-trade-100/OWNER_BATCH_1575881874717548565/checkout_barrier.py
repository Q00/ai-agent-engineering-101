"""Parent maintenance barrier for checkout closure (replaces global writer locks).

Actual-Root confirmed_apply / recover / reader_gate run ONLY inside a Barrier that is:
  * bound to an explicit parent approval file (approved + maintenance responsibility + restart disabled externally),
  * bound to source SHA, Root path, DB SHA and the authoritative generation record (owned actor pid/birth),
  * backed by a LIVE OS process census (never injected on the actual Root) that sees ZERO relevant writers:
    owned actor, any root forge/price/checkout/actor/worker, the Signer, any oneoff executor, and no interpreter
    whose identity cannot be inspected (unknown => refuse; absence of the owned identity alone is never "safe"),
  * re-checked inside the barrier right before commit (publish pointer) and before recovery roll-forward.
Repeated census is not a lock: the parent holds restart disabled externally and accepts that responsibility in the
approval. This module never stops/starts/installs anything and makes no network calls.

CLI (parent only):
  approval-template --db DB --generation-record GEN [--root R]       -> prints template (approved:false)
  proof        --approval A.json                                     -> read-only barrier proof
  apply        --approval A.json --sku SKU --inventory FULL.json --market-address ADDR [--now T]
  recover      --approval A.json
  reader-gate  --approval A.json
  verify-generation --root R --expect GENERATION_ID --files rel1,rel2,...   (read-only; post-restart gate)
  presale-dryrun --sku SKU [--db DB]                                 (read-only; never ready for sale)
  fixture-db-copy --db DB --out COPY.sqlite3                         (read-only SQLite backup + provenance)
"""
import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import checkout_bridge as cb
import checkout_closure as cc

HERE = Path(__file__).resolve().parent
ROOT = cc.ROOT
SCHEMA = 'checkout-barrier-approval-v1'
SOURCES = ('checkout_closure.py', 'checkout_barrier.py', 'checkout_bridge.py')
ACTIONS = ('confirmed_apply', 'recover', 'reader_gate')
INTERPRETERS = ('python', 'pythonw', 'py', 'node', 'bash', 'sh', 'powershell', 'pwsh', 'cmd', 'uv', 'hermes')
WRITER_MARKS = ('forge', 'price', 'checkout', 'actor', 'worker', 'signer', 'oneoff', 'launch', 'runtime', 'market',
                'restock', 'recurring', 'desk', 'preview')


class Refuse(cc.Refuse):
    pass


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def source_sha():
    return {n: _sha(HERE / n) for n in SOURCES}


def _norm(s):
    return (s or '').replace('\\', '/').lower()


def os_census():
    """Read-only complete process identities including actual cwd. Unknown relevant identity fails closed.
    The project venv lacks psutil; use the already-installed Hermes interpreter as a census-only subprocess.
    No package install, wallet, network or process control occurs."""
    code = """import json,os,time,psutil
rows=[]
for p in psutil.process_iter():
    r={'pid':p.pid}
    for key,fn in [('ppid',p.ppid),('name',p.name),('birth',p.create_time),('cmdline',p.cmdline),('cwd',p.cwd)]:
        try:r[key]=fn()
        except (psutil.Error,OSError):r[key]=None
    if isinstance(r.get('cmdline'),list):r['cmdline']=' '.join(r['cmdline'])
    rows.append(r)
print(json.dumps({'processes':rows,'taken_at':time.time()}))
"""
    helper = Path('C:/Users/qkrgk/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe')
    if not helper.is_file():
        raise Refuse('census_interpreter_unavailable')
    p = subprocess.run([str(helper), '-I', '-c', code], capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise Refuse('census_unavailable')
    try:
        result=json.loads(p.stdout)
    except ValueError:
        raise Refuse('census_invalid')
    return dict(result, source='os_live', self_pid=os.getpid())


def _ancestors(procs, pid):
    by = {p['pid']: p for p in procs}
    out, cur = set(), pid
    while cur in by and cur not in out:
        out.add(cur)
        cur = by[cur].get('ppid')
    return out


def classify(census, root, owned, signer_pid):
    """Return list of blocking findings (empty == zero relevant writers observed)."""
    r = _norm(str(Path(root).resolve()))
    procs = census.get('processes')
    if not isinstance(procs, list) or not procs:
        return ['census_empty']
    mine = _ancestors(procs, census.get('self_pid'))
    out = []
    for p in procs:
        pid, name = p.get('pid'), _norm(p.get('name')).rsplit('.exe', 1)[0]
        cmd, cwd = _norm(p.get('cmdline')), _norm(p.get('cwd'))
        if pid == owned['pid'] or (owned.get('cmdline') and cmd == _norm(owned['cmdline'])):
            out.append(f'owned_actor_running:{pid}')
            continue
        if signer_pid is not None and pid == signer_pid:
            out.append(f'signer_running:{pid}')
            continue
        if pid in mine:
            if pid != census.get('self_pid') and any(m in cmd for m in ('market_runtime', 'launch_round4', 'agent_kit', 'forge_runner', 'price_refresh', 'run_owner_oneoff')):
                out.append(f'writer_ancestor:{pid}')
            continue
        if r in cmd or (cwd and (cwd == r or cwd.startswith(r + '/'))):
            out.append(f'root_writer:{pid}')
            continue
        if name not in INTERPRETERS and not name.startswith(('python', 'node')):
            continue
        if not cmd:
            out.append(f'uninspectable_interpreter:{pid}')
        elif 'oneoff' in cmd:
            out.append(f'oneoff_executor:{pid}')
        elif r in cmd or (cwd and cwd.startswith(r)):
            out.append(f'root_writer:{pid}:' + ','.join(m for m in WRITER_MARKS if m in cmd))
        elif not cwd:
            out.append(f'unknown_cwd_interpreter:{pid}')
    return out


def _load_generation(path):
    g = json.loads(Path(path).read_text(encoding='utf-8'))
    pid, birth = g.get('pid', g.get('actor')), g.get('created', g.get('birth'))
    if type(pid) is not int or not isinstance(birth, (int, float)):
        raise Refuse('generation_record_without_owned_identity')
    return {'pid': pid, 'birth': birth, 'cmdline': g.get('cmdline'), 'cwd': g.get('cwd')}


def approval_template(root, db_path, generation_record):
    owned = _load_generation(generation_record)
    if cc._live_root(root):
        if Path(generation_record).resolve() != (ROOT / 'evaluation/forum-engagement-claude/generation.json').resolve():
            raise Refuse('non_authoritative_generation_record')
        candidates = [p for p in os_census()['processes'] if p['pid'] == owned['pid'] and p.get('birth') is not None and abs(p['birth'] - owned['birth']) < 0.0001]
        if len(candidates) != 1 or not candidates[0].get('cmdline') or not candidates[0].get('cwd'):
            raise Refuse('capture_owned_identity_before_maintenance')
        owned.update(cmdline=candidates[0]['cmdline'], cwd=candidates[0]['cwd'], birth_observed=candidates[0]['birth'], recorded_birth_resolution_seconds=0.0001)
    return {'schema': SCHEMA, 'approved': False, 'approved_by': None,
            'maintenance_responsibility_accepted': False, 'restart_disabled_externally': False,
            'root': str(Path(root).resolve()), 'db_path': str(Path(db_path).resolve()), 'db_sha256': _sha(db_path),
            'source_sha256': source_sha(), 'generation_record': str(Path(generation_record).resolve()),
            'generation_record_sha256': _sha(generation_record), 'owned_actor': owned, 'signer_pid': 18940,
            'actions': [], 'expires_at': None, 'oneoff_status': 'not_started',
            'oneoff_completion_receipt': None, 'oneoff_completion_sha256': None}


class Barrier:
    """Only constructed by establish(); sealed for exactly one resolved Root."""
    _TOKEN = object()

    def __init__(self, token, root, approval, census_fn):
        if token is not Barrier._TOKEN:
            raise Refuse('barrier_not_established')
        self.root, self.approval, self._census_fn = Path(root).resolve(), approval, census_fn
        self.proofs = []

    def sealed_for(self, root):
        return Path(root).resolve() == self.root

    def _check_bindings(self):
        a = self.approval
        if source_sha() != a['source_sha256']:
            raise Refuse('barrier_source_changed')
        if _sha(a['generation_record']) != a['generation_record_sha256']:
            raise Refuse('barrier_generation_record_changed')
        recorded = _load_generation(a['generation_record'])
        if any(recorded[k] != a['owned_actor'].get(k) for k in ('pid', 'birth')):
            raise Refuse('barrier_owned_identity_mismatch')
        if _sha(a['db_path']) != a['db_sha256']:
            raise Refuse('barrier_db_binding_mismatch')
        if cc._live_root(self.root):
            state = a.get('oneoff_status')
            if state not in ('not_started', 'completed'):
                raise Refuse('barrier_oneoff_not_completed')
            if state == 'completed':
                path = a.get('oneoff_completion_receipt')
                if not path or _sha(path) != a.get('oneoff_completion_sha256'):
                    raise Refuse('barrier_oneoff_receipt_binding')
                receipt = json.loads(Path(path).read_text(encoding='utf-8'))
                if receipt.get('state') != 'completed' or receipt.get('writer_count') != 0 or Path(receipt.get('root', '')).resolve() != self.root:
                    raise Refuse('barrier_oneoff_not_completed')
        if a.get('expires_at') is not None and time.time() > a['expires_at']:
            raise Refuse('barrier_approval_expired')

    def recheck(self, stage):
        self._check_bindings()
        census = self._census_fn()
        if cc._live_root(self.root) and (self._census_fn is not os_census or census.get('source') != 'os_live'):
            raise Refuse('injected_census_on_actual_root')
        found = classify(census, self.root, self.approval['owned_actor'], self.approval.get('signer_pid'))
        self.proofs.append({'stage': stage, 'taken_at': census.get('taken_at'), 'source': census.get('source'),
                            'process_count': len(census.get('processes') or []), 'blocking': found})
        if found:
            raise Refuse(f'barrier_active_writers@{stage}:' + ';'.join(found[:10]))
        return True


def establish(root, approval, action, *, census_fn=None):
    """Validate approval + bindings + a census that sees zero relevant writers. Returns a sealed Barrier."""
    root = Path(root).resolve()
    if not isinstance(approval, dict) or approval.get('schema') != SCHEMA:
        raise Refuse('barrier_approval_absent')
    if approval.get('approved') is not True or not approval.get('approved_by'):
        raise Refuse('barrier_not_approved')
    if approval.get('maintenance_responsibility_accepted') is not True or \
            approval.get('restart_disabled_externally') is not True:
        raise Refuse('barrier_maintenance_responsibility_not_accepted')
    if action not in ACTIONS or action not in (approval.get('actions') or []):
        raise Refuse('barrier_action_not_approved:' + str(action))
    if Path(approval.get('root') or '').resolve() != root:
        raise Refuse('barrier_root_mismatch')
    if not Path(approval.get('db_path') or '').is_file() or _sha(approval['db_path']) != approval.get('db_sha256'):
        raise Refuse('barrier_db_binding_mismatch')
    for k in ('source_sha256', 'generation_record', 'generation_record_sha256', 'owned_actor'):
        if not approval.get(k):
            raise Refuse('barrier_binding_missing:' + k)
    if cc._live_root(root) and census_fn is not None and census_fn is not os_census:
        raise Refuse('injected_census_on_actual_root')
    if cc._live_root(root):
        canonical = (ROOT / 'evaluation/forum-engagement-claude/generation.json').resolve()
        if Path(approval['generation_record']).resolve() != canonical:
            raise Refuse('non_authoritative_generation_record')
        if not all(approval['owned_actor'].get(k) is not None for k in ('pid', 'birth', 'cmdline', 'cwd')):
            raise Refuse('barrier_owned_identity_incomplete')
        if approval.get('signer_pid') != 18940:
            raise Refuse('barrier_signer_identity_mismatch')
    if census_fn is None:
        census_fn = os_census
    if cc._live_root(root) and census_fn is not os_census:
        raise Refuse('injected_census_on_actual_root')
    b = Barrier(Barrier._TOKEN, root, approval, census_fn)
    b.recheck('establish')
    return b


def verify_generation(root, expect, files):
    """Read-only reader generation check after the PARENT restart: published files must hash to `expect`."""
    if not files or len(files) != len(set(files)):
        raise Refuse('generation_file_set_empty_or_duplicate')
    for rel in files:
        cc._safe_rel(root, rel)
    g = cc.generation_of(root, files)
    clean = cc.txn_state(root) == 'clean' and all(v is not None for v in g['files'].values())
    return {'same_generation': clean and g['generation_id'] == expect,
            'disk_generation_only': True, 'actual_restarted_readers_verified': False, 'generation_id': g['generation_id'], 'expected': expect,
            'files': g['files'], 'txn_state': cc.txn_state(root), 'public_publication_allowed': False,
            'note': 'publication stays parent-gated; accepted:true is never flipped by code'}


def presale_dryrun(sku, *, root=ROOT, db_path=None):
    """New-SKU metadata / producer registration dry run BEFORE any purchase. Never ready for sale or deploy, even
    if readiness was preconfigured; no invented root cost/unit."""
    try:
        r = cc.inspect_pre_purchase(sku, root=root, db_path=db_path)
    except cc.Refuse as e:
        r = {'refused': str(e)}
    return {'sku': sku, 'dryrun': r, 'ready_for_sale': False, 'deploy': False, 'purchase_allowed': False,
            'purchase_performed': False, 'risk_hold_approval_received': False, 'invented_cost_or_unit': False,
            'metadata_plan': {'mode': 'pre_purchase_dryrun_only', 'sku': sku,
                'producer': 'unchanged native adaptive_price_refresh@4',
                'targets_after_confirm': [cb.BOUNDS_REL, cb.CHECKOUT_ACTIVATION_REL,
                    cb.SNAPSHOT_ACTIVATION_REL, f'{cb.JOURNAL_DIR}/{sku}.json'],
                'cost': None, 'unit': None, 'writes': 0,
                'fullsale_prerequisites': ['separate holding-risk approval before purchase',
                    'metadata and official producer/permission registration acceptance',
                    'confirmed receipt identity and native price parity',
                    'parent maintenance barrier and hash-verified commit',
                    'parent restart and actual reader same-generation evidence before public publication']}}


def fixture_db_copy(db_path, out):
    """Read-only SQLite backup (mode=ro URI) into a fixture copy + provenance. Never writes the source DB."""
    src_sha = _sha(db_path)
    src = sqlite3.connect(Path(db_path).resolve().as_uri() + '?mode=ro', uri=True)
    dst = sqlite3.connect(out)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return {'source': str(Path(db_path).resolve()), 'source_sha256_before': src_sha,
            'source_sha256_after': _sha(db_path), 'copy': str(Path(out).resolve()), 'copy_sha256': _sha(out),
            'mode': 'sqlite3 backup from mode=ro URI', 'taken_at': time.time()}


def _main(argv=None):
    ap = argparse.ArgumentParser(prog='checkout_barrier')
    ap.add_argument('cmd', choices=['approval-template', 'proof', 'apply', 'recover', 'reader-gate',
                                    'verify-generation', 'presale-dryrun', 'fixture-db-copy'])
    for a in ('--approval', '--root', '--db', '--generation-record', '--sku', '--inventory', '--market-address',
              '--expect', '--files', '--out'):
        ap.add_argument(a)
    ap.add_argument('--now', type=float)
    a = ap.parse_args(argv)
    root = Path(a.root or ROOT)
    try:
        if a.cmd == 'approval-template':
            out = approval_template(root, a.db or ROOT / cb.DB_REL, a.generation_record)
        elif a.cmd == 'verify-generation':
            out = verify_generation(root, a.expect, [f for f in (a.files or '').split(',') if f])
        elif a.cmd == 'presale-dryrun':
            out = presale_dryrun(a.sku, root=root, db_path=a.db)
        elif a.cmd == 'fixture-db-copy':
            out = fixture_db_copy(a.db, a.out)
        else:
            approval = json.loads(Path(a.approval).read_text(encoding='utf-8')) if a.approval else None
            root = Path((approval or {}).get('root') or root)
            action = {'proof': 'confirmed_apply', 'apply': 'confirmed_apply', 'recover': 'recover',
                      'reader-gate': 'reader_gate'}[a.cmd]
            b = establish(root, approval, action)
            if a.cmd == 'proof':
                out = {'barrier': 'established', 'root': str(b.root), 'proofs': b.proofs, 'writes': 0}
            elif a.cmd == 'recover':
                out = dict(cc.recover(root, barrier=b), proofs=b.proofs)
            elif a.cmd == 'reader-gate':
                out = {'reader_gate': cc.reader_gate(root, barrier=b), 'proofs': b.proofs}
            else:
                did, expected = cc.expected_unit_ids(approval['db_path'], a.sku)
                inv = cc.project_selected_inventory(json.loads(Path(a.inventory).read_text(encoding='utf-8')),
                                                    a.sku, expected)
                out = dict(cc.confirmed_apply(a.sku, inv, root=root, db_path=approval['db_path'],
                                              now=a.now or time.time(), market_address=a.market_address,
                                              barrier=b), decision_id=did, expected_units=expected,
                           receipts={'expectedUnitSet': expected}, proofs=b.proofs)
    except (cc.Refuse, OSError, ValueError, KeyError) as e:
        out = {'refused': str(e) or type(e).__name__}
    print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
    return 0 if 'refused' not in out and not out.get('reason') else 2


if __name__ == '__main__':
    sys.exit(_main())
