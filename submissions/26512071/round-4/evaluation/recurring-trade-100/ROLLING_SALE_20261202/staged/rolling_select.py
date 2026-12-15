"""ROLLING_SALE_20261202 stock price selection (owner chat 2026-12-02 "원래 있던 재고는 왜 없지").
select_stock(svc, sku): fixed owner RPC body {"sku"}. Facts = every NON-held unit of that SKU in the fresh authenticated
inventory + catalog list price + public ledger history of the SKU by grade + fee table + the acquisition floor. Exactly
ONE svc.model.complete with WORLD+FORMAT (the agent's official operating model); reply must SELECT_PRICE (int, cash-in
above the floor, <= list price) or HOLD. No retry. Sealed under .kit/rolling_private (tool-denied, never scratch).
Floor = the unit's own acquisition: original-route ledger intent (credits + signed gas, matched by SKU and cost) when
present, else inventory cost + GAS_FALLBACK (observed official maroo.pay gas). Never a code-chosen sale price."""
import hashlib, json, math, os, re, secrets, sqlite3, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STATE = ROOT / '.kit' / 'rolling_private'
DB_REL = '.kit/recurring_trade_100_v1.sqlite3'
GAS_FALLBACK = 852     # r11 (owner chat "실제 가스비로"): all 8 signed purchases paid 851.1-851.2 credits (9000 gwei)
SELECTION_MAX_AGE = 12 * 3600
TRAFFIC_UNTIL = 1796344898       # r18 owner traffic mode (owner chat "원가와 같이 팔고 모객" -> "적용해"): 24 h from adoption
TRAFFIC_BAND_PCT = 3


def traffic_max(lo, lst, now):
    """r18: during the owner traffic window the highest allowed price is break-even + 3%% (never above list)."""
    if now < TRAFFIC_UNTIL:
        return min(lst, lo + -(-lo * TRAFFIC_BAND_PCT // 100))
    return lst
FACTS_MARK = 'FACTS_JSON:'
# r49 owner chat "시장가로 낮춰": max price = market median sale price (24 h, public ledger), never below break-even
SELLTHROUGH_STATE = ROOT / 'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/CONTINUOUS_BUY_STATE/market_sellthrough_state.json'
MARKET_CAP_MAX_AGE_S = 2 * 3600
MARKET_CAP_MIN_SALES = 3


def market_median(sku, now=None, path=None):
    """-> {'median_sale_24h', 'sales_24h'} or None (stale/missing state or too few sales)."""
    now = time.time() if now is None else now
    try:
        s = json.loads(Path(path or SELLTHROUGH_STATE).read_text(encoding='utf-8'))
        if now - float(s.get('ok_at') or 0) > MARKET_CAP_MAX_AGE_S:
            return None
        a = sorted(int(x[2]) for x in s.get('settles') or [] if x[1] == sku and now - x[0] <= 86400 and int(x[2]) > 0)
    except (OSError, ValueError, TypeError, IndexError, KeyError):
        return None
    if len(a) < MARKET_CAP_MIN_SALES:
        return None
    m = a[len(a) // 2] if len(a) % 2 else (a[len(a) // 2 - 1] + a[len(a) // 2]) // 2
    return {'median_sale_24h': m, 'sales_24h': len(a)}


def market_cap(lo, hi, mm):
    """r49: cap hi at the market median, but never below lo (break-even) and never above the previous hi."""
    if not mm:
        return hi
    return min(hi, max(lo, mm['median_sale_24h']))
LEDGER_CACHE = ROOT / 'evaluation' / 'sales-monitor-30m' / 'price_snapshot_ledger.json'


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode('utf-8')).hexdigest()


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def fee(p):
    import maroo
    return maroo.fees(p)['shop']


def min_price(floor):
    """Smallest integer p with p - fee(p) > floor."""
    p = floor + 1
    while not p - fee(p) > floor:
        p += 1
    return p


def held_units(root):
    db = Path(root) / DB_REL
    con = sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)
    try:
        if not con.execute("select 1 from sqlite_master where type='table' and name='batch_hold_receipts'").fetchone():
            return None
        return {m for (f,) in con.execute('select facts from batch_hold_receipts') for m in lot_units(json.loads(f))}
    finally:
        con.close()


# r22 owner clearance (owner chat 2026-12-03 "2안 상품값까지 할인"): floor = goods cost only (gas waived) for these SKUs.
OWNER_CLEARANCE_SKUS = ('G02a83f63', 'G9cb0dff4', 'G0026722f')
OWNER_CLEARANCE_UNTIL = 1796526847


def owner_goods_floor(sku, now=None):
    return sku in OWNER_CLEARANCE_SKUS and (time.time() if now is None else now) < OWNER_CLEARANCE_UNTIL


def floor_for(root, u):
    """-> (floor_credits, basis dict)."""
    if owner_goods_floor(u.get('sku')):                # r22: owner clearance, goods cost only
        if not (type(u.get('cost')) in (int, float) and u['cost'] > 0):
            raise ValueError('cost_unknown')
        return int(math.ceil(u['cost'])), {'kind': 'owner_clearance_goods_only', 'cost': u['cost'],
                                           'until': OWNER_CLEARANCE_UNTIL}
    db = Path(root) / DB_REL
    con = sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)
    try:
        rows = con.execute("select i.id, i.credits, i.total_wei from intents i join outcomes o on o.intent_id = i.id "
                           "where i.sku = ? and i.status = 'signed' and o.status = 'confirmed'", (u['sku'],)).fetchall() \
            if con.execute("select 1 from sqlite_master where type='table' and name='intents'").fetchone() else []
    finally:
        con.close()
    match = [r for r in rows if int(r[1]) == u.get('cost')]
    if len(match) == 1:
        return -(-int(match[0][2]) // 10 ** 15), {'kind': 'ledger_intent', 'intent_id': match[0][0],
                                                  'credits': int(match[0][1]), 'total_wei': str(match[0][2])}
    if not (type(u.get('cost')) in (int, float) and u['cost'] > 0):
        raise ValueError('cost_unknown')
    return int(math.ceil(u['cost'])) + GAS_FALLBACK, {'kind': 'inventory_cost_plus_gas', 'cost': u['cost'],
                                                       'gas_fallback': GAS_FALLBACK}


def ledger_history(sku, market='https://market.ourolabs.ai', now=None):
    now = time.time() if now is None else now
    try:
        c = json.loads(LEDGER_CACHE.read_text(encoding='utf-8'))
        rows = list(c.get('rows') if isinstance(c, dict) else c)
    except (OSError, ValueError):
        rows = []
    out = {}
    for r in rows:
        d = r.get('data') or {}
        if r.get('kind') == 'settle' and r.get('round') == 4 and d.get('sku') == sku:
            out.setdefault(d.get('grade'), []).append((r['ts'], d.get('amount')))
    return {g: {'count': len(v), 'recent_prices': [a for _, a in sorted(v)[-8:]],
                'hours_since_last': round((now - max(t for t, _ in v)) / 3600, 1)} for g, v in out.items()}


OWN_SHOP = 'kimchyoungman'
_SHOP_NAME_RE = re.compile(r'^[^\x00-\x1f<>{}]{1,40}$')


def _get_json(url, timeout=6):
    import urllib.request
    req = urllib.request.Request(url, headers={'user-agent': 'round4-shop-price-survey'})
    with urllib.request.urlopen(req, timeout=timeout) as f:
        return json.loads(f.read(512 * 1024))


def competitor_prices(sku, market='https://market.ourolabs.ai', get=_get_json, max_cards=40):
    """r9 (owner chat "경쟁가 보여줘"): public asking prices of OTHER shops for this SKU. Only (shop, grade, int price)."""
    from concurrent.futures import ThreadPoolExecutor
    shops = get(market.rstrip('/') + '/api/shops')
    shops = shops.get('shops') if isinstance(shops, dict) else shops
    stocking = [s for s in shops or [] if isinstance(s, dict) and s.get('name') != OWN_SHOP
                and isinstance(s.get('stock'), dict) and isinstance(s['stock'].get(sku), int) and s['stock'][sku] > 0]
    units = sum(s['stock'][sku] for s in stocking)
    stocking.sort(key=lambda s: -s['stock'][sku])

    def one(s):
        url = str(s.get('url') or '')
        if not url.startswith('https://'):
            return []
        try:
            c = get(url.rstrip('/') + '/.well-known/agent-card.json')
        except Exception:
            return []
        name = s['name'] if isinstance(s.get('name'), str) and _SHOP_NAME_RE.match(s['name']) else None
        return [{'shop': name, 'grade': p['grade'], 'price': p['price']} for p in (c.get('products') or [])
                if isinstance(p, dict) and p.get('sku') == sku and p.get('grade') in ('A', 'B', 'C')
                and type(p.get('price')) is int and 0 < p['price'] < 10 ** 7] if name and isinstance(c, dict) else []

    with ThreadPoolExecutor(8) as ex:
        offers = sorted((o for os_ in ex.map(one, stocking[:max_cards]) for o in os_), key=lambda o: o['price'])
    by_grade = {}
    for o in offers:
        by_grade.setdefault(o['grade'], []).append(o['price'])
    return {'shops_stocking_this_sku': len(stocking), 'units_in_other_shops': units,
            'public_card_prices': offers[:15],
            'lowest_public_price_by_grade': {g: min(v) for g, v in sorted(by_grade.items())},
            'note': 'most shops do not publish prices on their card; these are only the published ones'}


def next_unit_only(root, inv, sku, units, now):
    """r10: of several units of one SKU keep only the one the frozen issuer hands out next (its own grade/floor).
    Unchanged when that unit is not among `units` (e.g. it is a held unit while these are stock units)."""
    if len(units) < 2:
        return units
    import sale_native as sn
    first = sn.issuer_first_unit(root, inv, sku, OWN_SHOP, now)
    return [u for u in units if u.get('unit') == first] or units


GAS_RECEIPTS = '.kit/rolling_private/gas_receipts.json'


def actual_gas_credits(root, signed_hash, value_wei, total_wei):
    """r11 (owner chat "실제 가스비로"): gas actually paid (official receipt) in credits, else the signed reservation."""
    reserved_wei = int(total_wei) - int(value_wei)
    reserved = -(-reserved_wei // (10 ** 15))
    try:
        rec = json.loads((Path(root) / GAS_RECEIPTS).read_text(encoding='utf-8'))[str(signed_hash).lower()]
        fee, used, price = rec['fee_wei'], rec['gas_used'], rec['effective_gas_price']
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return reserved
    if (type(fee) is int and type(used) is int and type(price) is int and rec.get('status') == 1
            and fee == used * price and 0 < fee <= reserved_wei):
        return -(-fee // (10 ** 15))
    return reserved


def lot_units(facts):
    """r13 bulk: inventory unit ids of ONE held receipt (one tx). [facts.unit] for a single-unit receipt; [] for a
    malformed lot (fail closed: nothing is priced from it)."""
    if not isinstance(facts, dict):
        return []
    lot = facts.get('lot')
    if lot is None:
        return [facts.get('unit')]
    us = lot.get('units') if isinstance(lot, dict) else None
    if (isinstance(us, list) and type(lot.get('n')) is int and lot['n'] == len(us) >= 2 and len(set(us)) == len(us)
            and all(isinstance(x, str) and x for x in us) and us[0] == facts.get('unit')):
        return list(us)
    return []


def gas_share(gas, n):
    """r13: a lot's one tx gas, split over its n units (ceil, so the n shares never undercount the real fee)."""
    return -(-int(gas) // max(1, int(n)))


def held_floor(root, u):
    """r5: a held unit's floor = fresh inventory goods cost + its own signed gas bound (same rule as rolling.held_offers)."""
    db = Path(root) / DB_REL
    con = sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)
    try:
        rows = con.execute("select r.facts, t.value, t.total_wei, t.signed_hash from batch_hold_receipts r join batch_tx_intents t "
                           "on t.unit_id = r.unit_id and t.status = 'signed'").fetchall()
    finally:
        con.close()
    m = [(int(v), int(t), h, len(lot_units(json.loads(f)))) for f, v, t, h in rows if u['unit'] in lot_units(json.loads(f))]
    if len(m) != 1 or type(u.get('cost')) is not int or u['cost'] <= 0:
        raise ValueError('held_floor_unknown')
    gas = gas_share(actual_gas_credits(root, m[0][2], m[0][0], m[0][1]), m[0][3])   # r11 actual fee, r13 lot split
    if owner_goods_floor(u.get('sku')):                # r22: owner clearance, gas waived
        return u['cost'], {'kind': 'owner_clearance_goods_only', 'goods': u['cost'], 'gas_credits_waived': gas,
                           'until': OWNER_CLEARANCE_UNTIL}
    goods = max(u['cost'], -(-(m[0][0] // 10 ** 15) // max(1, m[0][3])))   # r43 owner "매입가로 바꿔": paid unit price
    return goods + gas, {'kind': 'held_paid_plus_signed_gas', 'goods': goods, 'inventory_cost': u['cost'], 'gas_credits': gas}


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
    units = next_unit_only(root, inv, sku, units, now)  # r10 (owner chat "등급별로 바꿔"): price the unit sold next
    floors = {u['unit']: (floor_for(root, u) if mode == 'stock' else held_floor(root, u)) for u in units}
    floor = max(f for f, _ in floors.values())
    lst = None
    try:
        c = market.call('GET', '/api/catalog', 'shop'); c.raise_for_status(); cv = c.json()
        items = cv if isinstance(cv, list) else cv.get('items', cv.get('products', []))
        lst = next((x.get('list_price') for x in items if isinstance(x, dict) and x.get('sku') == sku), None)
    except Exception:
        lst = None
    if type(lst) is not int:
        raise ValueError('list_price_unknown')
    lo = min_price(floor)
    hi = traffic_max(lo, lst, now)
    mm = market_median(sku, now)
    hi = market_cap(lo, hi, mm)
    cur = current_listing(root, sku)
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
            'floor_credits': floor, 'min_price_credits': lo, 'max_price_credits': hi,
            'owner_traffic_mode': ({'until': TRAFFIC_UNTIL, 'goal': 'owner wants customer traffic: sell at about cost '
                                    '(break-even) to bring customers in; price between min_price_credits and '
                                    'max_price_credits'} if hi != lst or now < TRAFFIC_UNTIL else None),
            'owner_market_price_cap': ({'owner_chat': '시장가로 낮춰', 'market_median_sale_24h': mm['median_sale_24h'],
                                        'market_sales_24h': mm['sales_24h'],
                                        'rule': 'max_price_credits = market median sale price of this SKU over the last '
                                                '24 h (public ledger), never below min_price_credits (break-even)'}
                                       if mm else None),
            'shop_fee_by_price': {str(p): fee(p) for p in sorted({lo, lst})},   # r6: str keys survive the JSON round trip
            'market_history_by_grade': ledger_history(sku, now=now),
            'competitors': _competitors(sku),
            'storage': {'per_day_rate_on_goods_cost': inv.get('storage_per_day'),
                        'goods_lose_a_grade_every_hours': inv.get('goods_lose_a_grade_every_hours')},
            'question': ('Owner wants these existing units of this SKU sold (one price for the SKU). Choose the price most '
                         'likely to sell soon to an AI buyer given grade history and the competitors\' published prices '
                         '(competitors), between min_price_credits and max_price_credits, or HOLD. Never below '
                         'min_price_credits.')}


def _competitors(sku):
    try:
        return competitor_prices(sku)
    except Exception as e:
        return {'unavailable': type(e).__name__}


BRIEF = ('OWNER STOCK PRICE SELECTION (existing units; no purchase, no payment). Read FACTS below. Answer with ONE reply '
         'move whose args.data is exactly {"nonce", "input_digest", "decision": "SELECT_PRICE" or "HOLD", '
         '"price_credits": int or null, "sku"}. price_credits must be an integer >= min_price_credits and <= max_price_credits. '
         'Use the given nonce and input_digest verbatim.')


def _strict(text):
    def pairs(kv):
        d = {}
        for k, v in kv:
            if k in d:
                raise ValueError('duplicate key')
            d[k] = v
        return d
    t = text.strip()
    if t.startswith('```'):
        t = t.strip('`'); t = t[t.index('{'):] if '{' in t else t
    return json.loads(t, object_pairs_hook=pairs)


def validate(reply, f, nonce, digest):
    args = reply.get('args') if isinstance(reply, dict) else None
    data = args.get('data') if isinstance(args, dict) else None
    if reply.get('action') != 'reply' or not isinstance(data, dict):
        raise ValueError('reply_shape')
    if (data.get('nonce'), data.get('input_digest'), data.get('sku')) != (nonce, digest, f['sku']):
        raise ValueError('reply_binding')
    if data.get('decision') == 'HOLD':
        return 'hold', None
    p = data.get('price_credits')
    if data.get('decision') != 'SELECT_PRICE' or type(p) is not int:
        raise ValueError('reply_decision')
    if not (f['min_price_credits'] <= p <= f.get('max_price_credits', f['list_price']) <= f['list_price']):
        raise ValueError('price_outside_bounds')
    return 'selected', p


def _excl(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o600)
    try:
        os.write(fd, json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=1).encode('utf-8')); os.fsync(fd)
    finally:
        os.close(fd)


def select_stock(svc, sku, state=STATE, now=None, root=ROOT):
    now = time.time() if now is None else now
    if not (isinstance(sku, str) and len(sku) == 9 and sku[0] == 'G' and all(c in '0123456789abcdefABCDEF' for c in sku[1:])):
        return 400, {'ok': False, 'error': 'sku_invalid'}
    try:
        f = facts(svc, sku, now=now, root=root)
    except Exception as e:
        return 409, {'ok': False, 'error': 'facts_unavailable', 'error_class': type(e).__name__, 'detail': str(e)[:80]}
    nonce = 'st-' + secrets.token_hex(16)
    f['nonce'] = nonce
    digest = sha(canon(f))
    f['input_digest'] = digest
    system = svc.kit.WORLD + '\n\n' + svc.kit.FORMAT
    user = BRIEF + '\n' + FACTS_MARK + json.dumps(f, ensure_ascii=False, sort_keys=True)
    rec = {'schema': 'owner-stock-selection-v1', 'nonce': nonce, 'input_digest': digest, 'issued_at': now, 'facts': f,
           'system_sha256': sha(system), 'user_sha256': sha(user)}
    try:
        text = svc.model.complete([{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
                                  max_tokens=1500, timeout=170)
    except Exception as e:
        rec.update(outcome='model_error', error_class=type(e).__name__)
        _excl(Path(state) / 'sealed' / (nonce + '.json'), rec)
        return 502, {'ok': False, 'error': 'model_error', 'nonce': nonce}
    raw = text if isinstance(text, str) else json.dumps(text)
    rec['raw_model_reply_sha256'] = sha(raw)
    (Path(state) / 'raw').mkdir(parents=True, exist_ok=True)
    (Path(state) / 'raw' / (nonce + '.txt')).write_text(raw, encoding='utf-8')
    try:
        outcome, price = validate(_strict(raw), f, nonce, digest)
    except ValueError as e:
        outcome, price = 'rejected', None; rec['reason'] = str(e)
    rec.update(outcome=outcome, selected_price=price)
    _excl(Path(state) / 'sealed' / (nonce + '.json'), rec)
    return (200 if outcome != 'rejected' else 422), {'ok': outcome != 'rejected', 'outcome': outcome, 'nonce': nonce,
                                                     'price': price, 'reason': rec.get('reason')}


def load_selection(nonce, state=STATE, now=None, max_age=SELECTION_MAX_AGE):
    p = Path(state) / 'sealed' / (str(nonce) + '.json'); raw = p.read_bytes(); s = json.loads(raw)
    now = time.time() if now is None else now
    if s.get('outcome') != 'selected' or not (s['issued_at'] <= now < s['issued_at'] + max_age) \
            or type(s.get('selected_price')) is not int:
        raise ValueError('selection_not_usable')
    if sha(canon({k: v for k, v in s['facts'].items() if k != 'input_digest'})) != s['input_digest']:
        raise ValueError('selection_facts_digest')
    return s, sha(raw)
