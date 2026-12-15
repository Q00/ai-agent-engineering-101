"""ROLLING_SALE round 5 (owner chat 2026-12-02 "Yes, reprice"): a listed unit that is not selling can be RE-PRICED by
one sealed official Market AI selection. Held units keep their purchase receipt/decision binding; only the sale price
comes from the newer sealed selection (unit_mode 'held', price - fee > goods + signed gas, <= list price).
Stock and held selections now also show the model the current listing price and how long the unit has been in the
shop, so it can price to sell. Patches STAGED copies only."""
import shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
ST = HERE / 'staged'
for n in ('rolling.py', 'rolling_select.py'):
    shutil.copyfile(HERE / n, ST / n)

patch(ST / 'sale_service.py', [
("""                  'goods_credits', 'gas_credits', 'floor_credits', 'registry_price', 'consumer'}
""", """                  'goods_credits', 'gas_credits', 'floor_credits', 'registry_price', 'consumer'}
# ROLLING_SALE r5 (owner chat 2026-12-02 "Yes, reprice"): a held unit may be RE-PRICED by ONE sealed official Market AI
# selection (rolling_select, facts.unit_mode 'held'). The purchase receipt / decision binding is unchanged; the sale
# price is the selection's price (cash-in still above goods + signed gas, <= catalog list price).
_HELD_SEL_SRC_KEYS = _HELD_SRC_KEYS | {'selection_nonce', 'selection_sha256'}
"""),
("""            ok = (set(src) == _HELD_SRC_KEYS and src.get('kind') == HELD_KINDS.get(mode)
                  and all(type(src.get(k)) is int for k in ('receipt_id', 'unit_id', 'resale_credits', 'acquisition_credits',
                                                            'goods_credits', 'gas_credits', 'floor_credits', 'registry_price'))
                  and _sha64(src.get('decision_raw_sha256')) and src['resale_credits'] == o['price'] == src['registry_price']
""", """            resel = set(src) == _HELD_SEL_SRC_KEYS
            ok = (set(src) in (_HELD_SRC_KEYS, _HELD_SEL_SRC_KEYS) and src.get('kind') == HELD_KINDS.get(mode)
                  and all(type(src.get(k)) is int for k in ('receipt_id', 'unit_id', 'resale_credits', 'acquisition_credits',
                                                            'goods_credits', 'gas_credits', 'floor_credits', 'registry_price'))
                  and _sha64(src.get('decision_raw_sha256')) and o['price'] == src['registry_price']
                  and (src['resale_credits'] == o['price'] if not resel else
                       (isinstance(src.get('selection_nonce'), str) and src['selection_nonce'].startswith('st-')
                        and _sha64(src.get('selection_sha256'))))
"""),
("""            and decision.get('resale_credits') == v['price'] == src['resale_credits'] and raw_sha == src['decision_raw_sha256']
            and int(credits) == src['acquisition_credits'] and gas == src['gas_credits']):
        raise sn.Refuse('held_receipt_binding')
""", """            and decision.get('resale_credits') == src['resale_credits'] and raw_sha == src['decision_raw_sha256']
            and int(credits) == src['acquisition_credits'] and gas == src['gas_credits']):
        raise sn.Refuse('held_receipt_binding')
    if 'selection_nonce' not in src:
        if v['price'] != src['resale_credits']:
            raise sn.Refuse('held_receipt_binding')
    else:                                            # r5: re-priced by a sealed Market AI selection of THIS unit
        try:
            raw = (Path(root) / STOCK_SELECTION_DIR / (src['selection_nonce'] + '.json')).read_bytes()
            s = json.loads(raw)
        except (OSError, ValueError, KeyError, TypeError):
            raise sn.Refuse('held_selection_unavailable')
        f = s.get('facts') or {}
        mine = [x for x in f.get('units') or [] if isinstance(x, dict) and x.get('unit') == v['unit']]
        if not (hashlib.sha256(raw).hexdigest() == src['selection_sha256'] and s.get('outcome') == 'selected'
                and s.get('selected_price') == v['price'] and f.get('sku') == v['sku'] and f.get('unit_mode') == 'held'
                and len(mine) == 1 and mine[0].get('floor_credits') == src['floor_credits']
                and type(f.get('list_price')) is int and v['price'] <= f['list_price']):
            raise sn.Refuse('held_selection_binding')
        if not (_num(s.get('issued_at')) and s['issued_at'] <= now < s['issued_at'] + STOCK_MAX_AGE):
            raise sn.Refuse('held_selection_stale')
"""),
])

patch(ST / 'rolling.py', [
("""def held_offers(root, inv, names, now, state_dir, held_kind):
    \"\"\"-> (offers, skipped{unit: reason}). inv = fresh authenticated inventory dict; names = {sku: catalog name}.\"\"\"
""", """def held_offers(root, inv, names, now, state_dir, held_kind, selections=None):
    \"\"\"-> (offers, skipped{unit: reason}). inv = fresh authenticated inventory dict; names = {sku: catalog name}.
    selections (r5, owner chat "Yes, reprice") = {sku: (sealed held-mode selection, sha)}: a held unit listed in a
    usable selection is offered at the selected price (receipt binding unchanged); otherwise at the purchase decision.\"\"\"
"""),
("""        floor = goods + gas
        if type(price) is not int or not price - _fee(price) > floor:
            skipped[unit] = 'resale_not_above_acquisition'; continue
        offers.append({'kind': 'held', 'sku': sku, 'unit': unit, 'grade': u['grade'], 'price': price,
                       'name': str(names.get(sku) or u.get('name') or sku)[:80],
                       'price_source': {'kind': held_kind, 'receipt_id': rid, 'unit_id': uid,
                                        'decision_raw_sha256': raw_sha, 'resale_credits': price,
                                        'acquisition_credits': int(credits), 'goods_credits': goods, 'gas_credits': gas,
                                        'floor_credits': floor,
                                        'registry_price': price,
                                        'consumer': 'price_reader.price_for (original, STAGING -> Parent registry)'}})
""", """        floor = goods + gas
        resel = None
        sel = (selections or {}).get(sku)
        if sel:
            s, ssha = sel
            mine = [x for x in s['facts'].get('units') or [] if x.get('unit') == unit]
            sp = s.get('selected_price')
            if s['facts'].get('unit_mode') == 'held' and len(mine) == 1 and mine[0].get('floor_credits') == floor \\
                    and type(sp) is int and sp <= s['facts'].get('list_price', 0) and sp - _fee(sp) > floor:
                resel = {'selection_nonce': s['nonce'], 'selection_sha256': ssha}
                sale_price = sp
        if resel is None:
            sale_price = price
        if type(sale_price) is not int or not sale_price - _fee(sale_price) > floor:
            skipped[unit] = 'resale_not_above_acquisition'; continue
        src = {'kind': held_kind, 'receipt_id': rid, 'unit_id': uid, 'decision_raw_sha256': raw_sha, 'resale_credits': price,
               'acquisition_credits': int(credits), 'goods_credits': goods, 'gas_credits': gas, 'floor_credits': floor,
               'registry_price': sale_price, 'consumer': 'price_reader.price_for (original, STAGING -> Parent registry)'}
        src.update(resel or {})
        offers.append({'kind': 'held', 'sku': sku, 'unit': unit, 'grade': u['grade'], 'price': sale_price,
                       'name': str(names.get(sku) or u.get('name') or sku)[:80], 'price_source': src})
"""),
])

patch(ST / 'rolling_select.py', [
("""def facts(svc, sku, now=None, root=ROOT):
    now = time.time() if now is None else now
    market = svc.kit.mk.Market(svc.ctx['market']); market.token = svc.ctx['tokens']
    r = market.call('GET', '/api/inventory', 'shop'); r.raise_for_status(); inv = r.json()
    held = held_units(root) or set()
    units = [u for u in inv.get('units', []) if isinstance(u, dict) and u.get('sku') == sku and u.get('unit') not in held]
    if not units or any(u.get('grade') not in ('A', 'B', 'C') for u in units):
        raise ValueError('no_sellable_stock_unit')
    floors = {u['unit']: floor_for(root, u) for u in units}
""", """def held_floor(root, u):
    \"\"\"r5: a held unit's floor = fresh inventory goods cost + its own signed gas bound (same rule as rolling.held_offers).\"\"\"
    db = Path(root) / DB_REL
    con = sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)
    try:
        rows = con.execute("select r.facts, t.value, t.total_wei from batch_hold_receipts r join batch_tx_intents t "
                           "on t.unit_id = r.unit_id and t.status = 'signed'").fetchall()
    finally:
        con.close()
    m = [(int(v), int(t)) for f, v, t in rows if json.loads(f).get('unit') == u['unit']]
    if len(m) != 1 or type(u.get('cost')) is not int or u['cost'] <= 0:
        raise ValueError('held_floor_unknown')
    gas = -(-(m[0][1] - m[0][0]) // (10 ** 15))
    return u['cost'] + gas, {'kind': 'held_goods_plus_signed_gas', 'goods': u['cost'], 'gas_credits': gas}


def current_listing(root, sku):
    try:
        a = json.loads((Path(root) / 'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201'
                        '/service_state/SALE_SERVICE_ACTIVATION.json').read_text(encoding='utf-8'))
        ps = sorted({o['price'] for o in a.get('offers') or [] if isinstance(o, dict) and o.get('sku') == sku})
        return ps[0] if len(ps) == 1 else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def facts(svc, sku, now=None, root=ROOT):
    now = time.time() if now is None else now
    market = svc.kit.mk.Market(svc.ctx['market']); market.token = svc.ctx['tokens']
    r = market.call('GET', '/api/inventory', 'shop'); r.raise_for_status(); inv = r.json()
    held = held_units(root) or set()
    mode = 'stock'
    units = [u for u in inv.get('units', []) if isinstance(u, dict) and u.get('sku') == sku and u.get('unit') not in held]
    if not units:                                  # r5: only held units of this SKU -> re-price them (receipt kept)
        mode = 'held'
        units = [u for u in inv.get('units', []) if isinstance(u, dict) and u.get('sku') == sku and u.get('unit') in held]
    if not units or any(u.get('grade') not in ('A', 'B', 'C') for u in units):
        raise ValueError('no_sellable_stock_unit')
    floors = {u['unit']: (floor_for(root, u) if mode == 'stock' else held_floor(root, u)) for u in units}
"""),
("""    return {'schema': 'owner-stock-selection-facts-v1', 'sku': sku, 'product_name': units[0].get('name'),
            'list_price': lst, 'units': [{'unit': u['unit'], 'grade': u['grade'], 'kind': u.get('kind'),
                                          'expires_at': u.get('expires_at'), 'floor_credits': floors[u['unit']][0],
                                          'floor_basis': floors[u['unit']][1]} for u in units],
""", """    cur = current_listing(root, sku)
    return {'schema': 'owner-stock-selection-facts-v1', 'sku': sku, 'product_name': units[0].get('name'),
            'unit_mode': mode,
            'current_listing_price': cur,
            'listing_status': ('listed at current_listing_price in this shop and NOT sold yet; buyers can also buy this '
                               'SKU elsewhere, so the catalog list price alone does not make a sale') if cur else 'not listed',
            'list_price': lst, 'units': [{'unit': u['unit'], 'grade': u['grade'], 'kind': u.get('kind'),
                                          'expires_at': u.get('expires_at'), 'floor_credits': floors[u['unit']][0],
                                          'floor_basis': floors[u['unit']][1],
                                          'hours_in_shop': (round((now - u['supplied_at']) / 3600, 1)
                                                            if type(u.get('supplied_at')) in (int, float) else None)}
                                         for u in units],
"""),
])
print('r5 staged patches done')
