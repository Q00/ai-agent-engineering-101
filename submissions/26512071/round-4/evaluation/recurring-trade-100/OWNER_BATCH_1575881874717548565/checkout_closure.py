"""Checkout closure adapter for owner batch 1575881874717548565 (private, staged; never touches the live ROOT).

inspect_pre_purchase(sku, *, root, db_path)        readiness BEFORE any purchase (no confirmed outcome, no unit)
confirmed_apply(sku, snapshot, *, root, db_path, now, market_address)
                                                   AFTER a confirmed owner-batch purchase: cost register -> native v4
                                                   producer -> exact join (decision resale == native price) -> price
                                                   register + journal + staged (accepted:false) snapshot activation
build_oneoff_toolbox / run_owner_oneoff            owner one-off execution: raw SHA-identical generic_sku_checkout
                                                   body in a PRIVATE toolbox whose permission adds ONLY the DB-approved
                                                   SKU journal(+.tmp/.lock); runs the real forge_runner sandbox.
This is NOT an official forge success, NOT a generation-budget reset, and approval stays false.
"""
import hashlib
import importlib.util
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import checkout_bridge as cb

ROOT = cb.ROOT
SCRIPTS = ROOT.parents[2] / 'scripts/round4'
WORKER_SHIM = ROOT / 'evaluation/checkout-repair-20261126/worker_shim.py'
MARKET_ADDRESS_REL = 'evaluation/finance-strategy-review/live-finance-snapshot.json'
SHOP = 'kimchyoungman'
KIMCHI = 'G02f9f99c'
KNOWN = (KIMCHI, 'Ge7c7a1f6', 'Gee21123c', 'Gfb75cab6')
LOCK = '.checkout_closure.lock'
REQUIRES_CONFIRMED = ['confirmed_apply', 'build_oneoff_toolbox', 'run_owner_oneoff']
PRE_PURCHASE_APIS = ['inspect_pre_purchase']


class Refuse(cb.Refuse):
    pass


def _sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _kits():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    import maroo
    import market_kit
    return maroo, market_kit


def market_address(root=ROOT):
    """The market's cert-signing address as recorded by the market itself (live finance snapshot), read-only."""
    def find(x):
        if isinstance(x, dict):
            if isinstance(x.get('market_address'), str):
                return x['market_address']
            x = list(x.values())
        if isinstance(x, list):
            for v in x:
                r = find(v)
                if r:
                    return r
        return None
    a = find(cb._strict_load(Path(root) / MARKET_ADDRESS_REL))
    if not (isinstance(a, str) and re.fullmatch(r'0x[0-9a-fA-F]{40}', a)):
        raise Refuse('market_address_unavailable')
    return a


def verify_cert(cert, sig, address, shop=SHOP):
    """Exact market_kit.check_accept rule (maroo.verify over market_kit.canon(body)) + sender shop binding.
    Never mutates the cert."""
    maroo, mk = _kits()
    return isinstance(cert, dict) and isinstance(sig, str) and cert.get('shop') == shop \
        and maroo.verify(address, sig, mk.canon(cert)) is True


def _ps():
    """ROOT price_snapshot (native v4 adapter) loaded by exact pin; its CHILD/KIT_DIR resolve under ROOT."""
    p = ROOT / 'price_snapshot.py'
    if _sha_file(p) != cb.PINS['price_snapshot.py']:
        raise Refuse('source_mismatch:price_snapshot.py')
    spec = importlib.util.spec_from_file_location('price_snapshot_pinned', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _db_ro(db_path):
    return sqlite3.connect(Path(db_path).resolve().as_uri() + '?mode=ro', uri=True)


def _batch_authority(con, sku):
    names = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    if 'batch_amendment' not in names:
        raise Refuse('owner_batch_amendment_not_installed')
    v = con.execute('select version from batch_amendment').fetchall()
    if len(v) != 1 or v[0][0] != cb.BATCH_SCHEMA_VERSION:
        raise Refuse('owner_batch_amendment_version')
    if con.execute('select count(*) from batch_revocations').fetchone()[0]:
        raise Refuse('owner_batch_amendment_revoked')
    d = con.execute('select id, decision from batch_decisions where sku = ? order by id desc', (sku,)).fetchone()
    if d is None:
        raise Refuse('no_market_ai_batch_decision_for_sku')
    dec = json.loads(d[1])
    if dec.get('sku') != sku or not cb._int(dec.get('resale_credits')):
        raise Refuse('decision_sku_or_resale_mismatch')
    unresolved = con.execute("select count(*) from batch_units u left join batch_outcomes o on o.intent_id = u.id "
                             "where u.sku = ? and (o.status is null or o.status = 'unknown')", (sku,)).fetchone()[0]
    if unresolved:
        raise Refuse('unresolved_purchase_same_sku')
    return d[0], dec


def _permission_writes(root):
    _, _ = _kits()
    import forge_runner
    raw = (Path(root) / cb.PERMISSION_REL).read_text(encoding='utf-8')
    return forge_runner.parse_permission(raw)['permission']


def inspect_pre_purchase(sku, *, root=ROOT, db_path=None):
    """Read-only, BEFORE purchase. Never requires a confirmed outcome and never reads inventory units, so stale
    captured units cannot block readiness for a future fresh unit (that unit is checked by confirmed_apply)."""
    root = Path(root)
    out = {'sku': sku, 'phase': 'pre_purchase', 'ready': False, 'reason': None, 'checks': {},
           'pre_purchase_apis': PRE_PURCHASE_APIS, 'requires_confirmed_outcome_apis': REQUIRES_CONFIRMED}
    c = out['checks']
    try:
        bad = [k for k, v in cb.source_pins(root).items() if not v['ok']]
        if bad:
            raise Refuse('source_mismatch:' + ','.join(bad))
        if not (isinstance(sku, str) and re.fullmatch(r'G[0-9a-fA-F]{8}', sku)):
            raise Refuse('invalid_sku')
        if sku == KIMCHI:
            out['route'] = 'kimchi_dedicated'
            c['bounds_cost_register'] = sku in cb._strict_load(root / cb.BOUNDS_REL)['skus']
            raise Refuse('kimchi_route_separate:generic@6 hard-excludes G02f9f99c (line 38); kimchi uses its own '
                         'kimchi-checkout-v1 journal/tool, not this generic closure')
        mode, _ = _floor_fn_activation(root)
        c['price_reader_mode'] = mode
        if mode == 'closed':
            raise Refuse('price_reader_closed')
        perm = _permission_writes(root).get('write') or []
        trio = [f'{cb.JOURNAL_DIR}/{sku}.json', f'{cb.JOURNAL_DIR}/{sku}.json.tmp', f'{cb.JOURNAL_DIR}/{sku}.json.lock']
        if sku in KNOWN:
            out['route'] = 'generic_sku_checkout_official_permission'
            b = cb._strict_load(root / cb.BOUNDS_REL)
            a = cb._strict_load(root / cb.CHECKOUT_ACTIVATION_REL)
            own = _sha_file(root / cb.WRAPPER_REL)
            r = (a.get('checkout_registry') or {}).get(sku) if a.get('accepted') is True else None
            jp = root / cb.JOURNAL_DIR / f'{sku}.json'
            c.update(bounds_cost_register=sku in b['skus'],
                     price_register=isinstance(r, dict) and set(r) == cb.REGISTRY_KEYS and r['logic_sha256'] == own,
                     journal=jp.is_file(), official_permission_write=all(t in perm for t in trio))
            for k in ('bounds_cost_register', 'price_register', 'journal', 'official_permission_write'):
                if not c[k]:
                    raise Refuse('missing:' + k)
        else:
            out['route'] = 'owner_oneoff_adapter_after_confirm'
            if db_path is None:
                raise Refuse('db_required_for_new_sku')
            con = _db_ro(db_path)
            try:
                did, dec = _batch_authority(con, sku)
            finally:
                con.close()
            c.update(decision_id=did, decision_resale_credits=dec['resale_credits'],
                     official_permission_write=False, oneoff_permission_scope=trio)
        out['ready'] = True
    except Refuse as e:
        out['reason'] = str(e)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as e:
        out['reason'] = f'fail_closed:{type(e).__name__}:{e}'
    return out


def _floor_fn_activation(root):
    _, activation = cb._floor_fn(root)
    return activation(str(root))


def native_price(root, snapshot, now, ledger_rows=()):
    """Runs the UNCHANGED native v4 producer (price_snapshot.propose -> frozen adaptive_price_refresh@4 child) on
    root and writes root/adaptive_price_proposal.json. Returns the proposal record."""
    ps = _ps()
    rows = list(ledger_rows)
    ledger = {'state': 'ok', 'rows': rows, 'complete': True, 'error': None, 'gaps': [], 'link_breaks': [],
              'conflicts': [], 'cursor': rows[-1]['seq'] if rows else -1,
              'head_hash': rows[-1].get('hash') if rows else None}
    inv_body = {'units': cb._units(snapshot)}
    inv = ps.collect_inventory(lambda: {'status': 200, 'inventory': inv_body})
    return ps.propose(str(root), ps.load_bounds(str(root)), ledger, inv, now, (SHOP,))


TXN_DIR = '.checkout_closure_txn'          # common transaction manifest + staged generation + publish pointer
TXN_POINTER = 'PUBLISH'                     # exists (fsynced) => generation is committed and MUST roll forward


def _fsync_dir(d):
    if os.name == 'nt':                     # NTFS: directory handles cannot be fsynced; replace is metadata-journaled
        return
    fd = os.open(d, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_durable(path, raw):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.closure.tmp')
    with open(tmp, 'wb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    _fsync_dir(path.parent)


class _OsLock:
    """Real OS lock on root/LOCK (msvcrt on Windows, flock elsewhere); the OS releases it if the holder dies, so a
    crash never leaves a stale lock and two OS processes can never both publish."""
    def __init__(self, root):
        self.path = Path(root) / LOCK
        self.fd = None

    def acquire(self):
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR)
        try:
            if os.name == 'nt':
                import msvcrt
                os.lseek(fd, 0, 0)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self.fd = fd
        return True

    def release(self):
        if self.fd is not None:
            if os.name == 'nt':
                import msvcrt
                os.lseek(self.fd, 0, 0)
                msvcrt.locking(self.fd, msvcrt.LK_UNLCK, 1)
            os.close(self.fd)
            self.fd = None


def txn_state(root):
    """'clean' | 'prepared' (staged, not published: root untouched) | 'committed' (pointer durable: roll forward)."""
    d = Path(root) / TXN_DIR
    if (d / TXN_POINTER).exists():
        return 'committed'
    return 'prepared' if d.exists() else 'clean'


def _live_root(root):
    return Path(root).resolve() == ROOT.resolve()


def _require_barrier(root, barrier, action="confirmed_apply", db_path=None):
    """Actual Root: only a sealed parent maintenance barrier (checkout_barrier.Barrier) bound to this root."""
    if barrier is None and not _live_root(root):
        return None                                    # fixture roots without a barrier: original behaviour
    import checkout_barrier as cbar
    if not isinstance(barrier, cbar.Barrier) or not barrier.sealed_for(root):
        raise Refuse('live_root_requires_parent_maintenance_barrier')
    if action not in barrier.approval.get('actions', []):
        raise Refuse('barrier_action_not_approved:' + action)
    if db_path is not None and Path(db_path).resolve() != Path(barrier.approval['db_path']).resolve():
        raise Refuse('barrier_db_path_mismatch')
    barrier.recheck('entry:' + action)
    return barrier.recheck


def reader_gate(root, *, barrier=None):
    """State verification for readers/issuers: fail closed while a closure transaction is incomplete or the closure
    lock is held. None when clean, else the refusal reason. On the actual Root it only runs under the parent
    maintenance barrier (state verification, NOT a check-release concurrency fix)."""
    try:
        _require_barrier(root, barrier, "reader_gate")
    except Refuse as e:
        return str(e)
    st = txn_state(root)
    if st != 'clean':
        return 'closure_txn_incomplete:' + st
    lk = _OsLock(root)
    if not lk.acquire():
        return 'closure_lock_held'
    lk.release()
    return None


def _safe_rel(root, rel):
    p = Path(rel)
    root = Path(root).resolve()
    if not rel or p.is_absolute() or '..' in p.parts or root not in (root / p).resolve().parents:
        raise Refuse('closure_txn_bad_path:' + str(rel))
    return p


def _verify_staged(root, d):
    """Verify pointer->manifest and EVERY staged file hash/path before any root write. Returns (manifest, raws)."""
    m = json.loads((d / 'manifest.json').read_text(encoding='utf-8'))
    ptr = json.loads((d / TXN_POINTER).read_text(encoding='utf-8'))
    if ptr.get('manifest_sha256') != _sha_file(d / 'manifest.json'):
        raise Refuse('closure_txn_pointer_manifest_mismatch')
    raws = {}
    for rel, e in sorted(m['files'].items()):
        _safe_rel(root, rel)
        g = d / 'gen' / rel
        if not g.is_file():
            raise Refuse('closure_txn_staged_missing:' + rel)
        raw = g.read_bytes()
        if cb.sha(raw) != e['new_sha256']:
            raise Refuse('closure_txn_staged_corrupt:' + rel)
        if rel.startswith(cb.JOURNAL_DIR + '/') and e.get('old_sha256') is not None:
            raise Refuse('closure_txn_would_overwrite_signed_journal:' + rel)
        current = _sha_file(Path(root) / rel) if (Path(root) / rel).exists() else None
        if current not in (e.get('old_sha256'), e['new_sha256']):
            raise Refuse('closure_txn_current_preimage_mismatch:' + rel)
        raws[rel] = raw
    return m, raws


def generation_of(root, files):
    """Generation id = sha of canonical {rel: sha256} of the published files (reader generation verification)."""
    cur = {rel: (_sha_file(Path(root) / rel) if (Path(root) / rel).exists() else None) for rel in sorted(files)}
    return {'files': cur, 'generation_id': cb.sha(json.dumps(cur, sort_keys=True).encode())}


def _recover_locked(root, _barrier_check=None):
    """Caller holds the OS lock. prepared -> discard staged generation (root never touched); committed -> verify
    ALL staged hashes/paths first (a bad later file => ZERO writes), re-check the barrier, roll forward every
    file, validate every SHA, then drop the transaction."""
    import shutil
    root = Path(root)
    d = root / TXN_DIR
    st = txn_state(root)
    if st == 'clean':
        return {'recovered': 'clean'}
    if st == 'prepared':
        shutil.rmtree(d)
        return {'recovered': 'discarded_prepared'}
    m, raws = _verify_staged(root, d)
    if _barrier_check is not None:
        _barrier_check('recover')
    for rel, e in sorted(m['files'].items()):
        if not ((root / rel).exists() and _sha_file(root / rel) == e['new_sha256']):
            _write_durable(root / rel, raws[rel])
    bad = [rel for rel, e in m['files'].items() if _sha_file(root / rel) != e['new_sha256']]
    if bad:
        raise Refuse('closure_txn_commit_validation:' + ','.join(bad))
    shutil.rmtree(d)
    gen = generation_of(root, m['files'])
    return {'recovered': 'rolled_forward', 'files': sorted(m['files']), 'generation_id': gen['generation_id'],
            'generation': gen['files']}


def recover(root, *, barrier=None):
    try:
        chk = _require_barrier(root, barrier, "recover")
    except Refuse as e:
        return {'recovered': None, 'reason': str(e)}
    lk = _OsLock(root)
    if not lk.acquire():
        return {'recovered': None, 'reason': 'closure_lock_held'}
    try:
        return _recover_locked(root, chk)
    except Refuse as e:
        return {'recovered': None, 'reason': str(e), 'state': txn_state(root)}
    finally:
        lk.release()


def _publish_locked(root, new_files, *, _crash_after=None, _barrier_check=None):
    """Caller holds the OS lock. new_files {rel: bytes}. Stages generation + manifest (pre-image SHAs) durably,
    re-checks pre-images (CAS against writers that ignore the lock), writes the durable publish pointer, then
    replaces each file and validates. `_crash_after` is fault injection for the crash tests only."""
    import shutil
    root = Path(root)
    d = root / TXN_DIR
    if txn_state(root) != 'clean':
        raise Refuse('closure_txn_incomplete:' + txn_state(root))
    files = {}
    for rel, raw in new_files.items():
        _safe_rel(root, rel)
        pre = root / rel
        files[rel] = {'old_sha256': _sha_file(pre) if pre.exists() else None, 'new_sha256': cb.sha(raw)}
        _write_durable(d / 'gen' / rel, raw)
    _write_durable(d / 'manifest.json', json.dumps({'files': files}, sort_keys=True).encode())
    for rel, e in files.items():
        cur = _sha_file(root / rel) if (root / rel).exists() else None
        if cur != e['old_sha256']:
            shutil.rmtree(d)
            raise Refuse('closure_preimage_changed:' + rel)
    if _barrier_check is not None:
        try:
            _barrier_check('commit')                   # census re-checked inside the barrier before the pointer
        except Refuse:
            shutil.rmtree(d)
            raise
    if _crash_after == -1:
        os._exit(17)                                   # crash while only 'prepared'
    _write_durable(d / TXN_POINTER, json.dumps({'manifest_sha256': _sha_file(d / 'manifest.json')}).encode())
    _, raws = _verify_staged(root, d)                  # every staged file verified BEFORE the first replace
    for i, rel in enumerate(sorted(files)):
        if _crash_after is not None and i == _crash_after:
            os._exit(17)                               # crash between file replaces
        _write_durable(root / rel, raws[rel])
    return _recover_locked(root)


def _confirmed_receipt(db_path, sku, decision_id):
    """DB truth for THIS decision: every signed unit with a CONFIRMED outcome whose tx == signed_hash.
    Returns the exact receipt unit set {unit: facts+quote/tx}."""
    con = _db_ro(db_path)
    try:
        rows = con.execute(
            "select u.quote_id, u.signed_hash, o.tx_hash, o.facts, u.credits from batch_units u join batch_outcomes o "
            "on o.intent_id = u.id where u.sku = ? and u.decision_id = ? and u.status = 'signed' "
            "and o.status = 'confirmed'", (sku, decision_id)).fetchall()
    finally:
        con.close()
    out = {}
    for qid, signed, tx, facts, credits in rows:
        f = json.loads(facts)
        if not tx or tx != signed or f.get('qid') != qid or f.get('sku') != sku or not isinstance(f.get('unit'), str):
            raise Refuse('receipt_identity_mismatch')
        if f['unit'] in out:
            raise Refuse('receipt_duplicate_unit')
        out[f['unit']] = dict(f, quote_id=qid, tx_hash=tx, credits=credits)
    if not out:
        raise Refuse('no_confirmed_receipt_for_decision')
    return out


def expected_unit_ids(db_path, sku):
    """DB-derived expected unit set for the approved decision of `sku` (never caller-selected)."""
    con = _db_ro(db_path)
    try:
        did, _ = _batch_authority(con, sku)
    finally:
        con.close()
    return did, sorted(_confirmed_receipt(db_path, sku, did))


def project_selected_inventory(full_inventory, sku, expected_ids):
    """Server helper: FULL current inventory -> selected inventory. Same-SKU units are projected onto the
    DB-derived `expected_ids` only (other-owner / pre-existing same-SKU units dropped HERE and only here);
    other-SKU stock is preserved as-is. Every expected id must be present exactly once."""
    expected = list(expected_ids)
    if not expected or len(expected) != len(set(expected)):
        raise Refuse('expected_unit_set_invalid')
    units = [u for u in cb._units(full_inventory) if isinstance(u, dict)]
    same = [u for u in units if u.get('sku') == sku and u.get('unit') in set(expected)]
    ids = [u['unit'] for u in same]
    if len(ids) != len(set(ids)):
        raise Refuse('inventory_duplicate_unit')
    if set(ids) != set(expected):
        raise Refuse('inventory_missing_expected:' + ','.join(sorted(set(expected) - set(ids))))
    out = dict(full_inventory) if isinstance(full_inventory, dict) else {}
    out['units'] = [u for u in units if u.get('sku') != sku] + same
    return out


def _bind_snapshot_to_receipt(sku, snapshot, plan, receipt):
    """Fresh snapshot EXACT unit == a confirmed receipt unit; its signed tx/quote identical; grade/expiry/cost
    identical for every receipt unit present in the snapshot."""
    obs = plan['observed']
    r = receipt.get(obs['unit'])
    if r is None:
        raise Refuse('snapshot_unit_not_in_confirmed_receipt')
    if (r['tx_hash'], r['quote_id']) != (obs['tx_hash'], obs['quote_id']):
        raise Refuse('receipt_tx_or_quote_mismatch')
    # SELECTED inventory for this SKU must equal the DB receipt unit set exactly (no extra, no missing, no dups);
    # other-SKU stock is untouched. Callers holding FULL inventory use project_selected_inventory() first.
    ids = [u.get('unit') for u in cb._units(snapshot) if isinstance(u, dict) and u.get('sku') == sku]
    if len(ids) != len(set(ids)):
        raise Refuse('selected_unit_duplicate')
    if set(ids) != set(receipt):
        raise Refuse('selected_unit_set_mismatch:extra=%s,missing=%s' % (
            sorted(set(ids) - set(receipt)), sorted(set(receipt) - set(ids))))
    snap = {u.get('unit'): u for u in cb._units(snapshot) if isinstance(u, dict) and u.get('sku') == sku}
    for unit, f in receipt.items():
        u = snap.get(unit)
        if u is not None and (u.get('grade'), u.get('expires_at'), u.get('cost')) != (
                f.get('grade'), f.get('expires_at'), f.get('cost')):
            raise Refuse('receipt_unit_attributes_mismatch:' + unit)
    if r.get('grade') != obs['grade'] or r.get('expires_at') != obs['expires_at']:
        raise Refuse('receipt_grade_or_expiry_mismatch')


def confirmed_apply(sku, snapshot, *, root, db_path, now, market_address, shop=SHOP, ledger_rows=(),
                    _crash_after=None, barrier=None):
    """AFTER confirm. Computes the whole closure in a STAGED GENERATION (scratch copy; the unchanged native v4
    producer runs there), then publishes bounds/activation/snapshot-activation/proposal/journal through one durable
    transaction manifest + publish pointer under a real OS lock. Any refusal before the pointer => ZERO root
    writes. A crash after the pointer is rolled forward by recover(). Approval remains false."""
    import shutil
    import tempfile
    root = Path(root).resolve()
    if root == ROOT.resolve() and barrier is None:
        return {'applied': False, 'reason': 'live_root_refused_owner_run'}
    try:
        chk = _require_barrier(root, barrier, 'confirmed_apply', db_path)
    except Refuse as e:
        return {'applied': False, 'reason': str(e)}
    lk = _OsLock(root)
    if not lk.acquire():
        return {'applied': False, 'reason': 'closure_lock_held'}
    gen = Path(tempfile.mkdtemp(prefix='closure-gen-')) / 'root'
    try:
        if txn_state(root) != 'clean':
            raise Refuse('closure_txn_incomplete:' + txn_state(root))
        verifier = lambda cert, sig: verify_cert(cert, sig, market_address, shop)    # noqa: E731
        ins = cb.inspect_ready(sku, snapshot, root=root, db_path=db_path, now=now, cert_verifier=verifier, shop=shop)
        if not ins['ready']:
            raise Refuse(ins['reason'])
        plan = ins['plan']
        if plan['observed']['cert_signature'] != 'verified':
            raise Refuse('cert_not_verified')
        con = _db_ro(db_path)
        try:
            did, _ = _batch_authority(con, sku)
        finally:
            con.close()
        if did != plan['observed']['decision_id']:
            raise Refuse('approved_decision_mismatch')
        _bind_snapshot_to_receipt(sku, snapshot, plan, _confirmed_receipt(db_path, sku, did))
        resale = plan['observed']['resale_credits_market_ai']
        shutil.copytree(root, gen, ignore=shutil.ignore_patterns(LOCK, TXN_DIR, '__pycache__'))
        rels = [cb.BOUNDS_REL, cb.CHECKOUT_ACTIVATION_REL, cb.SNAPSHOT_ACTIVATION_REL, 'adaptive_price_proposal.json']
        before = {r: (root / r).read_bytes() for r in rels}
        bp, ap, sp = gen / cb.BOUNDS_REL, gen / cb.CHECKOUT_ACTIVATION_REL, gen / cb.SNAPSHOT_ACTIVATION_REL
        b = cb._strict_load(bp)
        b['skus'][sku] = plan['cost_register']['entry']
        cb._atomic_json(bp, b)
        rec = native_price(gen, snapshot, now, ledger_rows)
        n = (rec.get('prices') or {}).get(sku)
        if rec.get('status') != 'accepted' or not isinstance(n, dict) or type(n.get('price')) is not int:
            raise Refuse('native_price_unavailable:' + json.dumps(rec.get('rejected'), default=str)[:300])
        if n.get('unit') != plan['observed']['unit']:
            raise Refuse('native_unit_mismatch')
        if n['price'] != resale:
            raise Refuse(f'price_mismatch:native={n["price"]}!=decision={resale}')
        entry = dict(plan['price_register']['entry'], price_credits=n['price'])
        jrel = f'{cb.JOURNAL_DIR}/{sku}.json'
        created = not (root / jrel).exists()
        if created:
            (gen / jrel).parent.mkdir(parents=True, exist_ok=True)
            (gen / jrel).write_bytes(json.dumps(plan['journal']['initial'], ensure_ascii=False).encode('utf-8'))
        a = cb._strict_load(ap)
        old = a['checkout_registry'].get(sku)
        if old is not None and old != entry:
            raise Refuse('register_mismatch:price')
        a['checkout_registry'][sku] = entry
        cb._atomic_json(ap, a)
        staged = dict(cb._strict_load(sp))
        staged.update(_ps().closure_hashes(str(gen)))          # generation pins == pins after publish
        staged.update(accepted=False, generation_only=True, staged_checkout_closure={
            'sku': sku, 'native_price': n['price'], 'approval': False,
            'previous_activation_sha256': cb.sha(before[cb.SNAPSHOT_ACTIVATION_REL]),
            'proposal_sha256': _sha_file(gen / 'adaptive_price_proposal.json'),
            'unit': plan['observed']['unit'], 'tx_hash': plan['observed']['tx_hash'], 'decision_id': did})
        cb._atomic_json(sp, staged)
        mode, _ = _floor_fn_activation(gen)
        if mode != 'staging':
            raise Refuse('staged_activation_not_staging:' + mode)
        new_files = {r: (gen / r).read_bytes() for r in rels}
        if created:
            new_files[jrel] = (gen / jrel).read_bytes()
        if {r: (root / r).read_bytes() for r in rels} != before:
            raise Refuse('closure_preimage_changed_during_generation')
        if chk is not None:
            chk('pre_stage')
        pub = _publish_locked(root, new_files, _crash_after=_crash_after, _barrier_check=chk)
    except Refuse as e:
        return {'applied': False, 'reason': str(e), 'restored': txn_state(root) == 'clean'}
    finally:
        shutil.rmtree(gen.parent, ignore_errors=True)
        lk.release()
    return {'applied': True, 'approval': False, 'sku': sku, 'unit': plan['observed']['unit'],
            'decision_id': did, 'tx_hash': plan['observed']['tx_hash'], 'native_price': n['price'],
            'native_basis': n.get('basis'), 'price_credits': entry['price_credits'], 'journal_created': created,
            'price_reader_mode_after': mode, 'published_via': 'txn_manifest+publish_pointer',
            'bounds_sha256_after': _sha_file(root / cb.BOUNDS_REL),
            'snapshot_activation_sha256_after': _sha_file(root / cb.SNAPSHOT_ACTIVATION_REL),
            'checkout_activation_sha256_after': _sha_file(root / cb.CHECKOUT_ACTIVATION_REL),
            'generation_id': pub.get('generation_id'), 'generation': pub.get('generation'),
            'parent_next': 'parent restarts readers outside code, verifies SAME generation_id, then reviews and flips SNAPSHOT_ACTIVATION accepted:true (not done here)'}


def approved_new_sku(root, db_path):
    """The ONE batch SKU with a confirmed owner-batch purchase that is registered in root but absent from the
    official permission. Caller never supplies it."""
    con = _db_ro(db_path)
    try:
        skus = sorted({r[0] for r in con.execute(
            "select u.sku from batch_units u join batch_outcomes o on o.intent_id = u.id where u.status = 'signed' "
            "and o.status = 'confirmed' and o.tx_hash = u.signed_hash")})
        for s in skus:
            _batch_authority(con, s)
    finally:
        con.close()
    perm = _permission_writes(root).get('write') or []
    a = cb._strict_load(Path(root) / cb.CHECKOUT_ACTIVATION_REL)
    cand = [s for s in skus if s not in KNOWN and f'{cb.JOURNAL_DIR}/{s}.json' not in perm
            and s in a.get('checkout_registry', {}) and (Path(root) / cb.JOURNAL_DIR / f'{s}.json').is_file()]
    if len(cand) != 1:
        raise Refuse(f'approved_new_sku_not_unique:{cand}')
    return cand[0]


def build_oneoff_toolbox(root, db_path, workdir):
    """Private toolbox: logic.py/test.py raw bytes SHA-identical to the official tool; permission = official text
    with ONLY the DB-approved SKU journal(+.tmp,+.lock) appended to write. Every other key is asserted identical."""
    _kits()
    import forge_runner
    root = Path(root)
    sku = approved_new_sku(root, db_path)
    src = root / 'tools/generic_sku_checkout'
    logic = (src / 'logic.py').read_bytes()
    perm_raw = (src / 'permission.yml').read_bytes()
    if cb.sha(logic) != cb.PINS[cb.WRAPPER_REL] or cb.sha(perm_raw) != cb.PINS[cb.PERMISSION_REL]:
        raise Refuse('official_tool_source_mismatch')
    add = [f'{cb.JOURNAL_DIR}/{sku}.json', f'{cb.JOURNAL_DIR}/{sku}.json.tmp', f'{cb.JOURNAL_DIR}/{sku}.json.lock']
    text = perm_raw.decode('utf-8')
    m = re.search(r'(?m)^(  write: \[)([^\]]*)(\])', text)
    if m is None or text.count('  write: [') != 1:
        raise Refuse('permission_write_line_not_found')
    new = text[:m.end(2)] + ''.join(', ' + x for x in add) + text[m.end(2):]
    old_p, new_p = forge_runner.parse_permission(text), forge_runner.parse_permission(new)
    if new_p['permission'].pop('write') != old_p['permission'].pop('write') + add or new_p != old_p:
        raise Refuse('permission_widening_not_exact')
    tdir = Path(workdir) / 'generic_sku_checkout'
    tdir.mkdir(parents=True, exist_ok=False)
    (tdir / 'logic.py').write_bytes(logic)
    (tdir / 'test.py').write_bytes((src / 'test.py').read_bytes())
    (tdir / 'permission.yml').write_bytes(new.encode('utf-8'))
    assert cb.sha((tdir / 'logic.py').read_bytes()) == cb.PINS[cb.WRAPPER_REL]
    return {'tool_dir': tdir, 'sku': sku, 'added_write': add, 'logic_sha256': cb.sha(logic),
            'permission_sha256': cb.sha(new.encode('utf-8')), 'official_permission_sha256': cb.sha(perm_raw)}


def run_toolbox(tool_dir, root, args, *, signer, shop_address, inventory_path, shop=SHOP):
    """Real forge_runner.main (guard + Kit + signer client) via the existing worker_shim (httpx.get -> fixture
    inventory FakeRPC). Grants the signer a per-call capability for THIS toolbox's permission and revokes it."""
    _kits()
    import forge_runner
    perm = forge_runner.parse_permission((Path(tool_dir) / 'permission.yml').read_text(encoding='utf-8'))['permission']
    cap = signer.grant('generic_sku_checkout', perm, 60)
    req = {'args': args, 'market': 'https://market.ourolabs.ai', 'name': shop, 'root': str(root),
           'shop_url': 'https://shop.test', 'entities': ['shop'], 'addresses': {'shop': shop_address},
           'tokens': {'shop': 'fixture-token'}, 'signer': signer.url, 'cap': cap}
    try:
        p = subprocess.run([sys.executable, '-I', str(WORKER_SHIM), str(SCRIPTS), str(tool_dir), 'call',
                            str(inventory_path)], input=json.dumps(req), capture_output=True, text=True,
                           timeout=120, cwd=str(root), encoding='utf-8')
    finally:
        sent = signer.revoke(cap)
    line = next((x for x in reversed(p.stdout.splitlines()) if x.startswith(forge_runner.MARK)), None)
    if line is None:
        return {'ok': False, 'error': 'no_forge_result', 'stderr_tail': p.stderr[-800:], 'payments_sent': sent}
    out = json.loads(line[len(forge_runner.MARK):])
    out['payments_sent'] = sent
    out['raw_line'] = line
    return out


def run_owner_oneoff(root, db_path, task_id, data, *, workdir, signer, shop_address, inventory_path):
    """Owner one-off: caller gives only the checkout task (task_id + buyer data). The SKU is DERIVED from the DB
    (approved decision with a confirmed receipt) and injected only into the internal native args; a conflicting
    caller SKU is refused and caller path/permission keys are never accepted. Inventory units offered for this SKU
    must be exact confirmed-receipt units. Refuses the live ROOT and any incomplete closure txn."""
    if Path(root).resolve() == ROOT.resolve():
        return {'ok': False, 'error': 'live_root_refused_owner_run'}
    g = reader_gate(root)
    if g:
        return {'ok': False, 'error': g}
    if not isinstance(data, dict) or set(data) & {'path', 'paths', 'permission', 'journal', 'root', 'tool'}:
        return {'ok': False, 'error': 'caller_path_or_permission_refused'}
    sku = approved_new_sku(root, db_path)
    if 'sku' in data and data['sku'] != sku:
        return {'ok': False, 'error': f'caller_sku_conflicts_with_approved:{data["sku"]}!={sku}'}
    con = _db_ro(db_path)
    try:
        did, _ = _batch_authority(con, sku)
    finally:
        con.close()
    receipt = _confirmed_receipt(db_path, sku, did)
    inv = json.loads(Path(inventory_path).read_text(encoding='utf-8'))
    offered = [u for u in (inv.get('units') or []) if isinstance(u, dict) and u.get('sku') == sku]
    if not offered or any(u.get('unit') not in receipt for u in offered):
        return {'ok': False, 'error': 'inventory_unit_not_confirmed_receipt'}
    tb = build_oneoff_toolbox(root, db_path, workdir)
    if tb['sku'] != sku:
        return {'ok': False, 'error': 'approved_sku_changed'}
    out = run_toolbox(tb['tool_dir'], root, {'task_id': task_id, 'data': dict(data, sku=sku)}, signer=signer,
                      shop_address=shop_address, inventory_path=inventory_path)
    out['toolbox'] = {k: (str(v) if isinstance(v, Path) else v) for k, v in tb.items()}
    out['derived_sku'] = sku
    out['decision_id'] = did
    return out
