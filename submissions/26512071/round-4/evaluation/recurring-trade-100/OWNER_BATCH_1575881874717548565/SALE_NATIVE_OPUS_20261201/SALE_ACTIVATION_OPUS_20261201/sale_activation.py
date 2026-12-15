"""SALE_ACTIVATION_OPUS_20261201: Parent-only existing-stock sale activation/migration executor (STAGED, not applied to realRoot).

prepare : HMAC-sealed official SELECT_P (native_offer_approval) + re-verified native stage (native_candidate_evidence.verify on the
          CURRENT authenticated inventory) + ORIGINAL price_reader over the exact stage files + current cost_check at the selected
          price -> Parent-HMAC plan (root preimage shas, adopt shas, signed sale_service activation). TTL = min(seal, native, reader, MAX_TTL).
apply   : O_EXCL lock (a foreign lock is never taken over/deleted), preimage+source sha check, journal+backup, per-file os.replace of
          the original reader data (bounds/proposal/reader SNAPSHOT_ACTIVATION) + candidate HMC under its installed name
          hold_maintenance.py, postimage check, then the ORIGINAL reader on the adopted Root must return the identical P.
          Any ordinary failure restores preimages; a crash leaves journal 'applying' + lock -> Parent runs `recover`.
start   : unchanged sale_bootstrap.start_parent (production) with the adopted activation. No new service.
rollback: unchanged sale_service rollback (sticky REVOCATION + runtime ACK). Does NOT revoke already-issued JWTs.
No price decision, clamp, metadata or TTL renewal here; MarketAI selection and the original reader own the price."""
import hashlib, hmac, json, os, shutil, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SALE = HERE.parent
sys.path[:0] = [str(SALE), str(SALE.parent)]
import sale_service as ss  # noqa: E402
import native_offer_approval as n  # noqa: E402
import native_candidate_evidence as ev  # noqa: E402

PLAN_SCHEMA = 'parent-sale-activation-plan-v1'
HMC_CANDIDATE = SALE / 'candidate_hold_maintenance.py'
# Fix 1 (Parent case D): the actual launcher (D/PARENT_HOLD_LAUNCH.py -> parentbootstrap_helper) puts D on sys.path and
# imports D/hold_maintenance.py. Reader data stays at round Root; the HMC is installed at D, Root-relative.
D_REL = SALE.parent.resolve().relative_to(ss.sn.ROOT.resolve()).as_posix()
HMC_INSTALLED = D_REL + '/hold_maintenance.py'
MIN_KEY_BYTES = 32
MIN_KEY_DISTINCT = 8
READER_FILES = (ev.ps.BOUNDS, ev.ps.PROPOSAL, ev.reader.ACTIVATION)
LOCK = '.sale_activation.lock'


class Refuse(Exception):
    pass


class SimulatedCrash(BaseException):
    """Test-only process-death stand-in; never caught by apply's restore path."""


def _sha(p):
    p = Path(p)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def _canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':')).encode()


def _mac(key, body):
    return hmac.new(key, _canon(body), hashlib.sha256).hexdigest()


def _write_once(p, obj):
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(obj, f, sort_keys=True); f.flush(); os.fsync(f.fileno())


def _wj(p, obj):
    tmp = Path(str(p) + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, sort_keys=True); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, p)


def _put(src, dst):
    dst = Path(dst); dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + '.adopt.tmp'); shutil.copyfile(src, tmp)
    with open(tmp, 'rb+') as f:
        os.fsync(f.fileno())
    os.replace(tmp, dst)


def _need(ok, why):
    if not ok:
        raise Refuse(why)


def _check_key(key, why):
    """Fix 4: every authority entry point refuses a non-bytes, short, empty or degenerate (low-distinct) key."""
    _need(isinstance(key, bytes) and len(key) >= MIN_KEY_BYTES and len(set(key)) >= MIN_KEY_DISTINCT, why)


def _mode_for(root):
    return 'production' if Path(root).resolve() == ss.sn.ROOT.resolve() else 'fixture'


def prepare(cfg, sealed_path, ctx, inventory, now, key, generation, out_dir, hmc_candidate=HMC_CANDIDATE):
    _check_key(key, 'parent_authority_key_missing')
    root = Path(cfg.root).resolve()
    _need(str(root) == ctx.get('root'), 'context_root_mismatch')
    mode = _mode_for(root)
    try:
        body = n.verify_sealed(sealed_path, cfg)
    except (OSError, ValueError) as e:
        raise Refuse('seal_' + str(e))
    _need(body.get('outcome') == 'selected_native_p', 'seal_not_selected')
    _need((body.get('unit'), body.get('sku'), body.get('grade')) == (ss.UNIT, ss.SKU, ss.GRADE), 'seal_unit_sku_grade')
    price = body.get('selected_price')
    _need(type(price) is int and price == body.get('native_price'), 'seal_price_not_native_p')
    _need(type(body.get('ttl_expires_at')) in (int, float) and body['issued_at'] <= now < body['ttl_expires_at'], 'seal_expired')
    try:
        cand = ev.verify(cfg, now, ctx, inventory)
    except Exception as e:
        raise Refuse('native_stage_' + (str(e) or type(e).__name__)[:80])
    stage = Path(cand['stage'])
    sc = body.get('candidate') or {}
    _need((str(stage), cand['result_sha256'], cand['pointer_sha256']) == (sc.get('stage'), sc.get('result_sha256'), sc.get('pointer_sha256')),
          'seal_stage_provenance_mismatch')
    _need(cand['native_price'] == price, 'native_price_drift')
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    reg_sha = _sha(root / ss.sn.REGISTRY)
    _need(reg_sha is not None, 'root_checkout_registry_unavailable')  # missing is unavailable, never empty
    preview = out / ('preview_' + body['server_nonce'][:24])
    _need(not preview.exists(), 'duplicate_activation_plan')
    # Immutable closure: reader/adapter/child/frozen producer in the stage must equal Root's (no source rewrite).
    srcs = ('price_reader.py', *[f for k, f in ev.reader.CLOSURE.items() if f != ev.ps.BOUNDS])
    for nm in srcs:
        _need(_sha(stage / nm) is not None and _sha(stage / nm) == _sha(root / nm), 'closure_source_differs_from_root:' + nm)
    # Actual reader activation schema, produced in-stage by the native evidence path and adopted VERBATIM (no relabel).
    rec = ev.load(stage / ev.reader.ACTIVATION)
    _need(rec.get('accepted') is True and rec.get('generation_only') is False
          and rec.get('reader_sha256') == _sha(root / 'price_reader.py'), 'stage_reader_activation_not_root_pinned')
    for nm in READER_FILES:
        _put(stage / nm, preview / nm)
    for nm in (*srcs, ss.sn.REGISTRY):
        _put(root / nm, preview / nm)
    try:
        reader_price, src = ss.provide_price(preview, ss.SKU, ss.UNIT, ss.GRADE, now, mode)  # ORIGINAL reader over exact adopt files + Root registry
        cost = ss.cost_check(inventory, price, ss.UNIT)                                       # current selected-price fee/net
    except ss.sn.Refuse as e:
        raise Refuse(str(e))
    _need(reader_price == price, 'reader_price_not_selected_p')
    not_after = min(body['ttl_expires_at'], cand['ttl_expires_at'], src['ttl_expires_at'], now + ss.MAX_TTL)
    _need(not_after > now, 'ttl_exhausted')
    files = {nm: {'src': str(stage / nm), 'sha': _sha(stage / nm), 'pre': _sha(root / nm)} for nm in READER_FILES}
    files[HMC_INSTALLED] = {'src': str(Path(hmc_candidate).resolve()), 'sha': _sha(hmc_candidate), 'pre': _sha(root / HMC_INSTALLED)}
    # Production HOLD is installed at D; its absence there is unavailable, never 'create a new one'.
    _need(mode == 'fixture' or files[HMC_INSTALLED]['pre'] is not None, 'installed_hold_unavailable_at_launcher_path')
    _need(all(f['sha'] for f in files.values()), 'adopt_source_missing')
    aid = 'act-' + body['server_nonce'][:24] + '-g%d' % generation
    act = ss.sign_authority({
        'schema': ss.SCHEMA, 'sku': ss.SKU, 'unit': ss.UNIT, 'grade': ss.GRADE, 'activation_id': aid, 'price': price,
        'shop_url': ctx['shop_url'], 'created_at': now, 'not_after': not_after,
        'price_source': dict(src, ttl_expires_at=not_after, seal_sha256=_sha(sealed_path), seal_ttl=body['ttl_expires_at'],
                             native_ttl=cand['ttl_expires_at'], reader_ttl=src['ttl_expires_at']),
        'bind': ss.binding(root, ctx['wallet'], ctx['shop_url'], ctx['market'], generation)}, key)
    issues = ss.validate_activation(act, mode, now)
    _need(not issues, 'activation_invalid:' + ','.join(issues))
    plan = {'schema': PLAN_SCHEMA, 'mode': mode, 'root': str(root), 'activation_id': aid, 'files': files, 'activation': act,
            'pinned': {nm: _sha(root / nm) for nm in (*srcs, ss.sn.REGISTRY)},
            'not_after': not_after, 'cost': cost, 'seal_sha256': _sha(sealed_path), 'prepared_at': now,
            'note': 'fixture workflow only unless Parent applies to realRoot'}
    path = out / ('PLAN_%s.json' % aid)
    try:
        _write_once(path, {'body': plan, 'hmac': _mac(key, plan)})
    except FileExistsError:
        raise Refuse('duplicate_activation_plan')
    return path, plan


def load_plan(path, key):
    _check_key(key, 'plan_mac_authority_key_invalid')
    m = json.loads(Path(path).read_bytes())
    _need(isinstance(m.get('body'), dict) and hmac.compare_digest(str(m.get('hmac')), _mac(key, m['body'])), 'plan_mac')
    b = m['body']
    _need(b.get('schema') == PLAN_SCHEMA, 'plan_schema')
    root = Path(b.get('root') or '').resolve()
    _need(str(root) == b.get('root') and b.get('mode') == _mode_for(root), 'plan_root_mode_binding')
    act = b.get('activation') or {}
    bind = act.get('bind') or {}
    _need(bind.get('root') == str(root) and act.get('activation_id') == b.get('activation_id')
          and not ss.verify_authority(act, key, bind), 'plan_activation_binding')
    _need(set(b.get('files') or {}) == {*READER_FILES, HMC_INSTALLED}, 'plan_file_set')
    return b


def _classify(root, files):
    """Per target: 'pre' (approved preimage), 'post' (approved postimage) or 'foreign'."""
    out = {}
    for nm, rec in files.items():
        cur = _sha(root / nm)
        out[nm] = 'pre' if cur == rec['pre'] else 'post' if cur == rec['sha'] else 'foreign'
    return out


def _journal_matches_plan(journal, plan):
    jf, pf = journal.get('files') or {}, plan['files']
    if journal.get('activation_id') != plan['activation_id'] or set(jf) != set(pf):
        return False
    return all({k: jf[nm].get(k) for k in ('src', 'sha', 'pre')} == pf[nm] for nm in pf)


def _restore(root, journal, barrier=None):
    """Fix 2: classify EVERY target and verify every needed backup before the first replacement. Only our own approved
    postimage is ever replaced; any foreign/ambiguous target leaves the whole Root untouched and refuses."""
    state = _classify(root, journal['files'])
    foreign = sorted(nm for nm, s in state.items() if s == 'foreign')
    _need(not foreign, 'foreign_state_preserved:' + ','.join(foreign))
    for nm, rec in journal['files'].items():
        if rec['pre'] is not None and state[nm] == 'post':
            _need(_sha(rec['backup']) == rec['pre'], 'backup_mismatch_no_restore:' + nm)
    if barrier is not None:
        barrier('restore')
    for nm, rec in journal['files'].items():
        if state[nm] != 'post':
            continue
        dst = root / nm
        _need(_sha(dst) == rec['sha'], 'foreign_state_preserved:' + nm)  # compare-and-swap right before replace
        if rec['pre'] is None:
            dst.unlink()
        else:
            _put(rec['backup'], dst)
    _need(all(_sha(root / nm) == rec['pre'] for nm, rec in journal['files'].items()), 'restore_incomplete')


def barrier_findings(census, approval, cbar):
    """checkout_barrier.classify findings minus ONLY explicitly approved non-interpreter relays (e.g. the public
    cloudflared tunnels whose cwd is Root): exact pid + birth (1 ms) + executable name, never a Python/shell process."""
    found = cbar.classify(census, ss.sn.ROOT, approval.get('owned_actor') or {}, approval.get('signer_pid'))
    allowed = approval.get('allowed_relays') or []
    rows = {p.get('pid'): p for p in census.get('processes') or []}
    interp = tuple(cbar.INTERPRETERS)

    def exempt(f):
        kind, _, rest = f.partition(':')
        if kind != 'root_writer' or not rest.isdigit():
            return False
        p = rows.get(int(rest)) or {}
        name = str(p.get('name') or '').lower()
        base = name[:-4] if name.endswith('.exe') else name
        if base in interp or base.startswith(('python', 'node')):
            return False
        return any(r.get('pid') == p.get('pid') and isinstance(p.get('birth'), (int, float))
                   and abs(float(r.get('birth', -1)) - p['birth']) < 1e-3 and str(r.get('name', '')).lower() == name
                   for r in allowed)
    return [f for f in found if not exempt(f)]


def production_barrier(approval_path):
    """Fix 3 (actual Root): reuse the Parent maintenance census (D/checkout_barrier.os_census + classify: live OS
    process identities incl. cwd via the census-only interpreter). Approval binds Root, owned actor pid/birth/cmdline/cwd,
    signer pid, maintenance responsibility, externally disabled restart and an expiry. Re-checked at every stage; any
    owned actor / Root worker / signer / uninspectable interpreter refuses. Never stops/starts anything."""
    import checkout_barrier as cbar
    raw = Path(approval_path).read_bytes()
    a = json.loads(raw)
    _need(a.get('schema') == 'sale-activation-barrier-v1' and a.get('approved') is True and a.get('approved_by'),
          'barrier_not_approved')
    _need(a.get('maintenance_responsibility_accepted') is True and a.get('restart_disabled_externally') is True,
          'barrier_maintenance_responsibility_not_accepted')
    _need(Path(a.get('root') or '').resolve() == ss.sn.ROOT.resolve(), 'barrier_root_mismatch')
    owned = a.get('owned_actor') or {}
    _need(all(owned.get(k) is not None for k in ('pid', 'birth', 'cmdline', 'cwd')), 'barrier_owned_identity_incomplete')
    _need(type(a.get('expires_at')) in (int, float), 'barrier_expiry_missing')
    proofs = []

    def recheck(stage):
        _need(Path(approval_path).read_bytes() == raw, 'barrier_approval_changed')
        _need(time.time() < a['expires_at'], 'barrier_approval_expired')
        census = cbar.os_census()
        _need(census.get('source') == 'os_live', 'barrier_census_not_live')
        found = barrier_findings(census, a, cbar)
        proofs.append({'stage': stage, 'taken_at': census.get('taken_at'), 'n': len(census.get('processes') or []),
                       'blocking': found})
        _need(not found, 'barrier_active_writers@%s:%s' % (stage, ';'.join(found[:10])))
    recheck.proofs = proofs
    recheck.production = True
    return recheck


def _barrier_for(plan, barrier):
    if plan['mode'] == 'production':
        _need(callable(barrier) and getattr(barrier, 'production', False) is True
              and getattr(barrier, '__module__', None) == __name__, 'production_requires_parent_barrier')
    return barrier


def apply(plan_path, key, now, _fault=None, barrier=None):
    plan = load_plan(plan_path, key)
    root, out, aid = Path(plan['root']), Path(plan_path).parent, plan['activation_id']
    _need(now < plan['not_after'], 'plan_expired')
    barrier = _barrier_for(plan, barrier)
    jpath = out / ('APPLY_%s.journal.json' % aid)
    _need(not jpath.exists(), 'duplicate_apply_or_interrupted_requires_recover')
    lock = root / LOCK
    try:
        _write_once(lock, {'activation_id': aid, 'pid': os.getpid(), 'at': now})
    except FileExistsError:
        raise Refuse('adoption_lock_held_no_takeover')
    crashed = False
    try:
        if barrier is not None:
            barrier('apply_begin')
        for nm, rec in plan['files'].items():
            _need(_sha(root / nm) == rec['pre'], 'root_preimage_mismatch:' + nm)
            _need(_sha(rec['src']) == rec['sha'], 'adopt_source_tamper:' + nm)
        for nm, want in plan['pinned'].items():
            _need(_sha(root / nm) == want, 'pinned_root_source_drift:' + nm)
        bdir = out / ('backup_' + aid)
        bdir.mkdir()
        files = {}
        for nm, rec in plan['files'].items():
            b = bdir / nm
            if rec['pre'] is not None:
                b.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(root / nm, b)
                _need(_sha(b) == rec['pre'], 'backup_mismatch')
            files[nm] = dict(rec, backup=str(b))
        journal = {'activation_id': aid, 'state': 'applying', 'files': files, 'at': now}
        _write_once(jpath, journal)
        try:
            for i, (nm, rec) in enumerate(plan['files'].items()):
                if _fault:
                    _fault(i, nm)
                # Fix 3: compare-and-swap; a different writer's change since the preimage check is never overwritten.
                _need(_sha(root / nm) == rec['pre'], 'concurrent_writer_detected:' + nm)
                _put(rec['src'], root / nm)
                _need(_sha(root / nm) == rec['sha'], 'concurrent_writer_detected:' + nm)
            _need(all(_sha(root / nm) == rec['sha'] for nm, rec in plan['files'].items()), 'postimage_mismatch')
            a = plan['activation']
            try:
                price, src = ss.provide_price(root, ss.SKU, ss.UNIT, ss.GRADE, now, plan['mode'])
            except ss.sn.Refuse as e:
                raise Refuse('adopted_reader_' + str(e))
            _need(price == a['price'] and src['proposal_sha256'] == a['price_source']['proposal_sha256'], 'adopted_reader_not_identical_p')
            _need(src['ttl_expires_at'] >= a['not_after'], 'adopted_reader_ttl_shorter')
            _need(all(_sha(root / nm) == rec['sha'] for nm, rec in plan['files'].items()), 'postimage_changed_before_commit')
            if barrier is not None:
                barrier('apply_commit')
        except SimulatedCrash:
            crashed = True
            raise
        except BaseException as e:
            try:
                _restore(root, journal, barrier)
            except Refuse as r:
                # Foreign/ambiguous state: preserve everything; keep lock + journal so only a Parent can resolve it.
                crashed = True
                _wj(jpath, dict(journal, state='conflict_preserved', why=str(e)[:160], restore=str(r)[:160]))
                raise Refuse('apply_failed_foreign_state_preserved:' + str(r)) from e
            _wj(jpath, dict(journal, state='restored', why=str(e)[:160]))
            raise
        actp = out / ('ACTIVATION_%s.json' % aid)
        _write_once(actp, plan['activation'])
        _wj(jpath, dict(journal, state='applied', activation=str(actp)))
        return actp
    finally:
        if not crashed:
            try:
                if json.loads(lock.read_bytes()).get('activation_id') == aid:
                    lock.unlink()
            except (OSError, ValueError):
                pass


def recover(plan_path, key, barrier=None):
    plan = load_plan(plan_path, key)
    root, out, aid = Path(plan['root']), Path(plan_path).parent, plan['activation_id']
    barrier = _barrier_for(plan, barrier)
    jpath = out / ('APPLY_%s.journal.json' % aid)
    _need(jpath.is_file(), 'nothing_to_recover')
    j = json.loads(jpath.read_bytes())
    _need(j.get('state') == 'applying', 'nothing_to_recover')
    _need(_journal_matches_plan(j, plan), 'journal_plan_mismatch')
    lock = root / LOCK
    try:
        owner = json.loads(lock.read_bytes()).get('activation_id')
    except (OSError, ValueError):
        owner = None
    _need(owner == aid, 'recover_requires_own_interrupted_lock')
    if barrier is not None:
        barrier('recover_begin')
    _restore(root, j, barrier)
    _wj(jpath, dict(j, state='restored', why='recover'))
    if lock.is_file() and json.loads(lock.read_bytes()).get('activation_id') == aid:
        lock.unlink()
    return 'restored'


def start(args, key):
    import sale_bootstrap as boot
    act = json.loads(Path(args.activation).read_bytes())
    return boot.start_parent(args, act, key)


def rollback(activation_id, state_dir=None, wait=10.0):
    return ss.main(['rollback', '--activation-id', activation_id, '--state-dir', str(state_dir or ss.STATE_DIR), '--wait', str(wait)])


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['prepare', 'apply', 'recover', 'start', 'rollback'])
    ap.add_argument('--authority-key-file'); ap.add_argument('--plan'); ap.add_argument('--activation')
    ap.add_argument('--sealed'); ap.add_argument('--context'); ap.add_argument('--inventory'); ap.add_argument('--generation', type=int)
    ap.add_argument('--out', default=str(HERE / 'parent_plans')); ap.add_argument('--activation-id'); ap.add_argument('--wait', type=float, default=10.0)
    ap.add_argument('--state-dir', default=str(ss.STATE_DIR))
    for k in ('maintenance-approval', 'route-approval', 'scope-approval', 'barrier-approval'):
        ap.add_argument('--' + k)
    a = ap.parse_args(argv)
    if a.cmd == 'rollback':
        return rollback(a.activation_id, a.state_dir, a.wait)
    key = Path(a.authority_key_file).read_bytes() if a.authority_key_file else b''
    try:
        if a.cmd == 'prepare':
            ctx = json.loads(Path(a.context).read_bytes()); inv = json.loads(Path(a.inventory).read_bytes())
            p, plan = prepare(n.default_config(), a.sealed, ctx, inv, time.time(), key, a.generation, a.out)
            r = {'plan': str(p), 'activation_id': plan['activation_id'], 'not_after': plan['not_after'], 'price': plan['activation']['price']}
        elif a.cmd in ('apply', 'recover'):
            bar = production_barrier(a.barrier_approval) if a.barrier_approval else None
            if a.cmd == 'apply':
                r = {'activation': str(apply(a.plan, key, time.time(), barrier=bar))}
            else:
                r = {'recover': recover(a.plan, key, barrier=bar)}
            if bar is not None:
                r['barrier_proofs'] = bar.proofs
        else:
            rc, issues = start(a, key)
            print(json.dumps({'cmd': 'start', 'rc': rc, 'problems': issues}))
            return rc
    except Refuse as e:
        print(json.dumps({'cmd': a.cmd, 'state': 'REFUSED', 'why': str(e)}))
        return 4
    print(json.dumps(dict(r, cmd=a.cmd)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
