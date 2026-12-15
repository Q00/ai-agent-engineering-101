"""ROLLING_SALE_20261202 renewer (owner chat 2026-12-02 "판매 코드 수정해라"). Parent role: holds the sale authority
key, builds the Parent-HMAC v2 activation, never prints keys/tokens/JWT/raw model text. One run = at most one renewal.
  gather            : (old or new actor running) save fresh inventory + a fresh Market AI clearance selection (if the
                      owner mandate still runs) into this folder for a later offline build.
  build GATHER.json : offline build with the CURRENT code (after adoption) -> plan file path (nothing written live).
  renew             : scheduled tick. Fresh inventory via the owned RPC; offers = clearance (reuses the current sealed
                      selection while the mandate runs) + every eligible held unit. Renews when the offer set changed or
                      < RENEW_BEFORE_S remain. Writes registry entries (CAS) + new journals + the activation (atomic).
Refuses while any supervisor transition lock exists or when the reader is not STAGING. With nothing sellable it still
renews an EMPTY offer list before expiry, so the phase stays open and new held units can be listed without a restart."""
import hashlib, json, os, sys, time, urllib.request
from pathlib import Path

WIN = Path(__file__).resolve().parent
ROOT = Path('C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4')
D = ROOT / 'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565'
SALE = D / 'SALE_NATIVE_OPUS_20261201'
ROLL = ROOT / 'evaluation/recurring-trade-100/ROLLING_SALE_20261202'
CLR = ROOT / 'evaluation/recurring-trade-100/CLEARANCE_KLEENEX_20261201'
KEY = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_sale_window_v1/sale_authority.key')
MANDATE = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_clearance_v1/OWNER_CLEARANCE_MANDATE.json')
SUPERVISOR_LOCK = D / 'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
LOCK = WIN / 'RENEW.lock'
LOG = WIN / 'renew_log.jsonl'
RENEW_BEFORE_S = 3600
MANDATE_MARGIN_S = 900
sys.path[:0] = [str(SALE), str(D), str(ROLL), str(CLR)]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).is_file() else None


def log(rec):
    rec = dict(rec, at=time.time())
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + '\n')
    print(json.dumps(rec, ensure_ascii=False, default=str))


def names():
    cache = WIN / 'catalog_names.json'
    try:
        c = json.loads(cache.read_text(encoding='utf-8'))
        if time.time() - c['at'] < 86400:
            return c['names']
    except (OSError, ValueError, KeyError):
        pass
    req = urllib.request.Request('https://market.ourolabs.ai/api/catalog', headers={'user-agent': 'round4-shop-renewer'})
    with urllib.request.urlopen(req, timeout=30) as f:
        rows = json.loads(f.read())
    rows = rows if isinstance(rows, list) else rows.get('items') or rows.get('catalog') or []
    n = {r['sku']: r.get('name') for r in rows if isinstance(r, dict) and isinstance(r.get('sku'), str)}
    cache.write_text(json.dumps({'at': time.time(), 'names': n}, ensure_ascii=False), encoding='utf-8')
    return n


def inventory():
    import batch_cli
    code, inv = batch_cli._rpc('GET', 'inventory')
    if code != 200 or not isinstance(inv, dict) or not isinstance(inv.get('units'), list):
        raise RuntimeError('inventory_unavailable:%s' % code)
    return inv


def current_activation(ss):
    try:
        return json.loads((ss.STATE_DIR / 'SALE_SERVICE_ACTIVATION.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def clearance_from_current(ss, cur, now):
    """Reuse the sealed Market AI clearance selection already bound in the current activation (v1 or v2)."""
    for v in ss.offers_of(cur) if cur else []:
        src = v.get('price_source') or {}
        if src.get('kind') == ss.CLEARANCE_KINDS['production'] and now < src.get('mandate_expires_at', 0) - MANDATE_MARGIN_S:
            o = {k: v[k] for k in ('sku', 'unit', 'grade', 'price')}
            o.update(kind='clearance', name=ss.PRODUCT_NAME, price_source=src)
            return o
    return None


def build_offers(ss, rl, cl, inv, now, cur=None, selection_nonce=None, allow_rpc=True):
    offers = []
    mine = [u for u in inv['units'] if u.get('unit') == cl.UNIT and u.get('grade') == cl.GRADE]
    claimed = (ss.STATE_DIR / ('CLAIM_%s.json' % cl.UNIT)).exists()
    if mine and not claimed:
        try:
            m, msha = cl.load_mandate(MANDATE, now=now)
        except ValueError:
            m = None
        if m and now < m['expires_at'] - MANDATE_MARGIN_S:
            o = None
            if selection_nonce:
                sel, ssha = cl.load_selection(selection_nonce, now=now)
                o = rl.clearance_offer(sel, ssha, m, msha, MANDATE, ss.CLEARANCE_KINDS['production'], ss.PRODUCT_NAME)
            else:
                o = clearance_from_current(ss, cur, now)
            if o is not None:
                offers.append(o)
    held, skipped = rl.held_offers(ROOT, inv, names(), now, ss.STATE_DIR, ss.HELD_KINDS['production'],
                                   selections=held_selections(inv, now, allow_rpc=allow_rpc))
    stock, sk2 = stock_offers(ss, rl, inv, now, cur, exclude={o['unit'] for o in offers + held}, allow_rpc=allow_rpc)
    skipped.update(sk2)
    import sale_native as sn
    kept, dropped = rl.harmonize(offers + held + stock, inv, lambda sku: sn.issuer_first_unit(ROOT, inv, sku, ss.sn.SHOP if hasattr(ss.sn, 'SHOP') else 'kimchyoungman', now))
    skipped.update(dropped)
    return kept, skipped


SEL_CACHE = WIN / 'stock_selection_cache.json'
HOLD_RETRY_S = 3 * 3600
RESELECT_AFTER_S = 3 * 3600          # r5 (owner chat "Yes, reprice"): an unsold listing is re-priced every 3 h


def next_only(by, inv, now):
    """r10 (owner chat "등급별로 바꿔"): same rule as rolling_select.next_unit_only -> identical unit sets both sides."""
    import sale_native as sn
    out = {}
    for sku, us in by.items():
        first = sn.issuer_first_unit(ROOT, inv, sku, sn.SHOP if hasattr(sn, 'SHOP') else 'kimchyoungman', now)
        out[sku] = [first] if len(us) > 1 and first in us else us
    return out


def stock_offers(ss, rl, inv, now, cur, exclude, allow_rpc=True):
    """Existing NON-held units (not already offered) -> one sealed Market AI selection per SKU. Reuses a usable
    selection (same unit set, younger than RESELECT_AFTER_S); otherwise asks the owned RPC once per SKU. HOLD/refusal
    outcomes are cached for HOLD_RETRY_S so the model is not asked every tick."""
    import rolling_select as rs
    held = rs.held_units(ROOT) or set()
    by = {}
    for u in inv['units']:
        if isinstance(u, dict) and u.get('unit') not in held and u.get('unit') not in exclude and u.get('grade') in ('A', 'B', 'C'):
            by.setdefault(u['sku'], []).append(u['unit'])
    sels, skipped = selections(rs, next_only(by, inv, now), now, allow_rpc)
    offers, sk = rl.stock_offers(ROOT, inv, sels, now, ss.STATE_DIR, ss.STOCK_KINDS['production'], names(), held)
    return offers, dict(skipped, **sk)


def held_selections(inv, now, allow_rpc=True):
    """r5: SKUs whose sellable units are ALL held -> one sealed held-mode Market AI selection per SKU (re-price)."""
    import rolling_select as rs
    held = rs.held_units(ROOT) or set()
    by, other = {}, set()
    for u in inv['units']:
        if not (isinstance(u, dict) and u.get('grade') in ('A', 'B', 'C')):
            continue
        if u.get('unit') in held:
            by.setdefault(u['sku'], []).append(u['unit'])
        else:
            other.add(u['sku'])
    by = {s: us for s, us in by.items() if s not in other}
    sels, _ = selections(rs, next_only(by, inv, now), now, allow_rpc)
    return {s: v for s, v in sels.items() if v[0]['facts'].get('unit_mode') == 'held'}


def selections(rs, by, now, allow_rpc):
    try:
        cache = json.loads(SEL_CACHE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        cache = {}
    sels, skipped = {}, {}
    for sku, units in sorted(by.items()):
        c = cache.get(sku) or {}
        sel = None
        if c.get('nonce'):
            try:
                s, ssha = rs.load_selection(c['nonce'], now=now)
                if sorted(x['unit'] for x in s['facts']['units']) == sorted(units) and now - s['issued_at'] < RESELECT_AFTER_S:
                    sel = (s, ssha)
            except (OSError, ValueError):
                sel = None
        if sel is None and c.get('outcome') not in (None, 'selected') and now - c.get('at', 0) < HOLD_RETRY_S                 and sorted(c.get('units') or []) == sorted(units):
            for un in units:
                skipped[un] = 'stock_selection_' + c['outcome']
            continue
        if sel is None and allow_rpc:
            import batch_cli
            code, r = batch_cli._rpc('POST', 'stock-select', {'sku': sku}, timeout=240)
            if code in (200, 422) or r.get('error') in ('facts_unavailable', 'model_error'):   # never cache transport errors
                cache[sku] = {'nonce': r.get('nonce'), 'outcome': r.get('outcome') or r.get('error') or str(code), 'at': now,
                              'units': units, 'price': r.get('price')}
            if code == 200 and r.get('outcome') == 'selected':
                sel = rs.load_selection(r['nonce'], now=time.time())   # issued inside the actor after our tick began
        if sel is None:
            for un in units:
                skipped.setdefault(un, 'stock_selection_' + str((cache.get(sku) or {}).get('outcome')))
            continue
        sels[sku] = sel
    SEL_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding='utf-8')
    return sels, skipped


def write_docs(ss, rl, offers, inv):
    kinds = {u['sku']: u['kind'] for u in inv['units'] if isinstance(u, dict)}
    reg, create = rl.documents(ROOT, offers, kinds)
    for doc in create.values():
        rl.write_journal(ROOT, doc)
    p = ROOT / rl.REGISTRY
    old = p.read_bytes()
    new = json.dumps(reg, ensure_ascii=False, indent=1).encode('utf-8')
    if json.loads(old) != reg:
        if p.read_bytes() != old:
            raise RuntimeError('registry_cas_conflict')
        (WIN / 'registry_history').mkdir(exist_ok=True)
        (WIN / 'registry_history' / ('PARENT_ACTIVATION.%d.json' % int(time.time()))).write_bytes(old)
        tmp = Path(str(p) + '.renew.tmp'); tmp.write_bytes(new); os.replace(tmp, p)
    for o in offers:
        pf = ss.sn.price_facts(ROOT, o['sku'], o['unit'], o['grade'], time.time())
        if pf['reader_mode'] != 'staging' or pf['registry_price'] != o['price']:
            raise RuntimeError('reader_not_staging_or_registry_mismatch:' + o['sku'])
    return sorted(create)


def ctx_of(cur):
    b = cur['bind']
    return {'wallet': b['wallet'], 'shop_url': cur['shop_url'], 'market': b['market']}, b['generation']


def main(argv):
    cmd = argv[0]
    import sale_service as ss, rolling as rl, clearance as cl
    now = time.time()
    if cmd == 'gather':
        import batch_cli
        inv = inventory()
        out = {'inventory': inv, 'at': now, 'selection_nonce': None, 'current': current_activation(ss)}
        try:
            m, _ = cl.load_mandate(MANDATE, now=now)
            if now < m['expires_at'] - MANDATE_MARGIN_S:
                code, sel = batch_cli._rpc('POST', 'clearance-select', None, timeout=240)
                out['selection'] = {'http': code, **{k: sel.get(k) for k in ('outcome', 'nonce', 'price', 'reason')}}
                if code == 200 and sel.get('outcome') == 'selected':
                    out['selection_nonce'] = sel['nonce']
        except ValueError:
            pass
        p = WIN / ('GATHER_%d.json' % int(now))
        p.write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
        print(json.dumps({'gather': str(p), 'units': len(inv['units']), 'selection': out.get('selection')}, ensure_ascii=False))
        return 0
    if cmd == 'offers':                      # read-only dry run (needs a running actor for the inventory RPC)
        offers, skipped = build_offers(ss, rl, cl, inventory(), now, current_activation(ss))
        print(json.dumps({'offers': [(o['kind'], o['sku'], o['unit'], o['price']) for o in offers], 'skipped': skipped},
                         ensure_ascii=False)); return 0
    if cmd == 'build':
        g = json.loads(Path(argv[1]).read_text(encoding='utf-8'))
        offers, skipped = build_offers(ss, rl, cl, g['inventory'], now, g.get('current'), g.get('selection_nonce'), allow_rpc=False)
        docs = write_docs(ss, rl, offers, g['inventory'])
        ctx, gen = ctx_of(g['current'])
        act = rl.build_v2(ss, ROOT, offers, ctx, gen, KEY.read_bytes(), now)
        probs = ss.validate_activation(act, 'production', now)
        if probs:
            print(json.dumps({'build': 'REFUSED', 'problems': probs})); return 4
        p = WIN / ('ACTIVATION_%s.json' % act['activation_id'])
        p.write_text(json.dumps(act, indent=1, ensure_ascii=False), encoding='utf-8')
        print(json.dumps({'build': str(p), 'offers': [(o['kind'], o['sku'], o['price']) for o in offers], 'journals_created': docs,
                          'not_after': act['not_after'], 'skipped': skipped}, ensure_ascii=False))
        return 0
    if cmd == 'renew':
        if SUPERVISOR_LOCK.exists():
            log({'renew': 'skip', 'why': 'supervisor_transition_lock'}); return 0
        try:
            fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.write(fd, str(os.getpid()).encode()); os.close(fd)
        except FileExistsError:
            if time.time() - LOCK.stat().st_mtime < 900:
                log({'renew': 'skip', 'why': 'renew_lock'}); return 0
            LOCK.unlink(); return 0
        try:
            cur = current_activation(ss)
            if cur is None or not ss.is_v2(cur):
                log({'renew': 'skip', 'why': 'current_not_v2'}); return 0
            inv = inventory()
            offers, skipped = build_offers(ss, rl, cl, inv, now, cur)
            key_now = sorted((o['kind'], o['sku'], o['unit'], o['price']) for o in offers)
            key_cur = sorted((o['kind'], o['sku'], o['unit'], o['price']) for o in cur['offers'])
            remaining = cur['not_after'] - now
            if key_now == key_cur and remaining > RENEW_BEFORE_S:
                log({'renew': 'noop', 'remaining_s': round(remaining), 'offers': len(offers), 'skipped': skipped}); return 0
            docs = write_docs(ss, rl, offers, inv)
            ctx, gen = ctx_of(cur)
            act = rl.build_v2(ss, ROOT, offers, ctx, gen, KEY.read_bytes(), now)
            probs = ss.validate_activation(act, 'production', now)
            if probs:
                log({'renew': 'REFUSED', 'problems': probs}); return 4
            (WIN / 'history').mkdir(exist_ok=True)
            (WIN / 'history' / ('ACTIVATION_%s.json' % act['activation_id'])).write_text(json.dumps(act, indent=1), encoding='utf-8')
            ss._wj(ss.STATE_DIR / 'SALE_SERVICE_ACTIVATION.json', act)
            log({'renew': 'written', 'activation_id': act['activation_id'], 'offers': [(o['kind'], o['sku'], o['price']) for o in offers],
                 'journals_created': docs, 'not_after': act['not_after'], 'reason': 'changed' if key_now != key_cur else 'expiring',
                 'skipped': skipped})
            return 0
        finally:
            try:
                LOCK.unlink()
            except OSError:
                pass
    raise SystemExit('unknown command')


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as e:
        log({'error': type(e).__name__, 'detail': str(e)[:300]}); sys.exit(2)
