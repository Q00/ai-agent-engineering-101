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
HMC_INSTALLED = 'hold_maintenance.py'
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


def prepare(cfg, sealed_path, ctx, inventory, now, key, generation, out_dir, hmc_candidate=HMC_CANDIDATE):
    _need(isinstance(key, bytes) and len(key) >= 32, 'parent_authority_key_missing')
    root = Path(cfg.root).resolve()
    _need(str(root) == ctx.get('root'), 'context_root_mismatch')
    mode = 'production' if root == ss.sn.ROOT.resolve() else 'fixture'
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
    m = json.loads(Path(path).read_bytes())
    _need(isinstance(m.get('body'), dict) and hmac.compare_digest(str(m.get('hmac')), _mac(key, m['body'])), 'plan_mac')
    return m['body']


def _restore(root, journal):
    for nm, rec in journal['files'].items():
        dst = root / nm
        if rec['pre'] is None:
            if dst.is_file() and _sha(dst) == rec['sha']:
                dst.unlink()
        elif _sha(dst) != rec['pre']:
            _put(rec['backup'], dst)
    _need(all(_sha(root / nm) == rec['pre'] for nm, rec in journal['files'].items()), 'restore_incomplete')


def apply(plan_path, key, now, _fault=None):
    plan = load_plan(plan_path, key)
    root, out, aid = Path(plan['root']), Path(plan_path).parent, plan['activation_id']
    _need(now < plan['not_after'], 'plan_expired')
    jpath = out / ('APPLY_%s.journal.json' % aid)
    _need(not jpath.exists(), 'duplicate_apply_or_interrupted_requires_recover')
    lock = root / LOCK
    try:
        _write_once(lock, {'activation_id': aid, 'pid': os.getpid(), 'at': now})
    except FileExistsError:
        raise Refuse('adoption_lock_held_no_takeover')
    crashed = False
    try:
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
                _put(rec['src'], root / nm)
            _need(all(_sha(root / nm) == rec['sha'] for nm, rec in plan['files'].items()), 'postimage_mismatch')
            a = plan['activation']
            try:
                price, src = ss.provide_price(root, ss.SKU, ss.UNIT, ss.GRADE, now, plan['mode'])
            except ss.sn.Refuse as e:
                raise Refuse('adopted_reader_' + str(e))
            _need(price == a['price'] and src['proposal_sha256'] == a['price_source']['proposal_sha256'], 'adopted_reader_not_identical_p')
            _need(src['ttl_expires_at'] >= a['not_after'], 'adopted_reader_ttl_shorter')
        except SimulatedCrash:
            crashed = True
            raise
        except BaseException as e:
            _restore(root, journal); _wj(jpath, dict(journal, state='restored', why=str(e)[:160]))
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


def recover(plan_path, key):
    plan = load_plan(plan_path, key)
    root, out, aid = Path(plan['root']), Path(plan_path).parent, plan['activation_id']
    jpath = out / ('APPLY_%s.journal.json' % aid)
    j = json.loads(jpath.read_bytes())
    _need(j['state'] == 'applying', 'nothing_to_recover')
    _restore(root, j)
    _wj(jpath, dict(j, state='restored', why='recover'))
    lock = root / LOCK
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
    for k in ('maintenance-approval', 'route-approval', 'scope-approval'):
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
        elif a.cmd == 'apply':
            r = {'activation': str(apply(a.plan, key, time.time()))}
        elif a.cmd == 'recover':
            r = {'recover': recover(a.plan, key)}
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
