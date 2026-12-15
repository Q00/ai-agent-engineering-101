"""food_candidates v2 (operator): the food catalog the shop restocks from, plus customer_asked_out_of_stock -
foods customers asked for in the last LOOKBACK_H hours that we had none of (logs/lost_deals.jsonl, written by
log_lost_deal and restock_shoutout), each matched to catalog food SKUs that buy_food_lot can buy.
It only reads; it buys nothing and blocks nothing."""
import json, math, re, time
import httpx

LOOKBACK_H = 24                      # lost deals this recent count
MAX_GROUPS = 15                      # asked items returned, most asked first
OPTIONS = 3                          # catalog SKUs offered per asked item
MATCH_SECS = 4                       # matching time budget inside the tool's 20 s (3 requests x 4 s + this)
HTTP_SECS = 4
LOST = 'logs/lost_deals.jsonl'
SOLD = 'ops/best_sellers_data.json'   # market-wide sales (ledger), refreshed by the operator's cron
OUT_OF_STOCK = ('재고없음', '재고 없음', '품절')
STOP = {'국내산', '국산', '수입산', '손질', '두절', '특대', '대용량', '소용량', '소포장', '포장', '내외', '또는', '오늘',
        '등급', '상품', '일반', '신선', '구이용', '찌개용', '팩', '개입', '세트'}
_clock = time.time
_mono = time.monotonic


def fetch(base, token):
    """(catalog, supply-prices, inventory) from the market."""
    h = {'authorization': 'Bearer ' + token}
    with httpx.Client(timeout=HTTP_SECS, follow_redirects=True) as c:
        return (c.get(base + '/api/catalog').json(), c.get(base + '/api/supply-prices').json(),
                c.get(base + '/api/inventory', headers=h).json())


def read_lost(path=LOST):
    rows = []
    try:
        lines = open(path, encoding='utf-8', errors='replace').read().splitlines()[-5000:]   # recent rows only
    except FileNotFoundError:
        return rows
    for line in lines:
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(r, dict):
            rows.append(r)
    return rows


def market_sold(path=SOLD):
    """{sku: market-wide sales in the file's window}; {} when the file is missing or unreadable (ranking only)."""
    try:
        rows = json.load(open(path, encoding='utf-8')).get('sales') or []
    except Exception:
        return {}
    if not isinstance(rows, list):
        return {}
    out = {}
    for r in rows:
        if isinstance(r, list) and len(r) > 1 and isinstance(r[1], str):
            out[r[1]] = out.get(r[1], 0) + 1
    return out


def out_of_stock(r):
    reason, stock = str(r.get('reason', '')), str(r.get('grade_stock', ''))
    return any(k in reason for k in OUT_OF_STOCK) or stock.replace(' ', '') in ('재고0', '0', '0개')


def tokens(text):
    return [t[:12] for t in re.findall(r'[가-힣A-Za-z]{2,}', str(text)[:40]) if t not in STOP][:8]   # bounded work


def common(t, name):
    """Length of the longest piece of token t (2+ letters) that appears in name."""
    for n in range(len(t), 1, -1):
        for i in range(len(t) - n + 1):
            if t[i:i + n] in name:
                return n
    return 0


def score(toks, name):
    name = name.replace(' ', '')
    return sum(c for c in (common(t, name) for t in toks) if c >= 2)


def held_by_sku(inv, now):
    out = {}
    for u in (inv.get('units') or []) if isinstance(inv, dict) else []:
        if not isinstance(u, dict):
            continue
        exp = u.get('expires_at')
        if isinstance(exp, (int, float)) and not isinstance(exp, bool) and 0 < exp <= now:
            continue                                    # past its date: not stock
        s = u.get('sku') or u.get('id') or u.get('item')
        if isinstance(s, str) and s:
            out[s] = out.get(s, 0) + 1
    return out


def asked_out_of_stock(lost, foods, held, now, sold=None):
    """Group recent out-of-stock asks by the item text and attach the catalog food SKUs that match it best
    (most matching letters; then the ones the market sells most; then the shortest name)."""
    sold = sold or {}
    foods = [x for x in foods if isinstance(x.get('sku'), str)]
    by_sku = {x['sku']: x for x in foods}
    groups = {}
    for r in lost:
        try:
            ts = r.get('ts')
            if isinstance(ts, bool) or not isinstance(ts, (int, float)): continue
            ts = float(ts)
            if not math.isfinite(ts) or not 0 <= now - ts <= LOOKBACK_H * 3600 or not out_of_stock(r): continue
        except (OverflowError, ValueError, TypeError):
            continue                                    # one bad row is skipped, not the whole list
        item = re.sub(r'\s+', ' ', str(r.get('item') or r.get('sku') or '')).strip()[:60]
        sku = str(r.get('sku') or '')
        key = sku if sku in by_sku else re.sub(r'\s+', ' ', item)
        if not key:
            continue
        g = groups.setdefault(key, {'asks': 0, 'customers': set(), 'last': 0, 'items': [], 'sku': sku if sku in by_sku else None})
        g['asks'] += 1
        if r.get('customer'):
            g['customers'].add(str(r['customer']))
        g['last'] = max(g['last'], ts)
        if item and item not in g['items'] and len(g['items']) < 3:
            g['items'].append(item)
    out, seen = [], {}
    order = sorted(groups.values(), key=lambda g: (-len(g['customers']), -g['asks'], -g['last']))
    stop = _mono() + MATCH_SECS
    for g in order[:MAX_GROUPS * 2]:                    # bounded work: only the most asked are matched
        if _mono() > stop:
            break                                       # the tool must answer well inside its 20 s limit
        if g['sku']:
            ranked = [(99, by_sku[g['sku']])]
        else:
            toks = list(dict.fromkeys(t for it in g['items'] for t in tokens(it)))[:8]
            if not toks:
                continue
            scored = []
            for i, x in enumerate(foods):
                if i % 500 == 0 and _mono() > stop:
                    break
                scored.append((score(toks, str(x.get('name', ''))), x))
            ranked = sorted(scored, key=lambda p: (-p[0], -sold.get(p[1]['sku'], 0), len(str(p[1].get('name', '')))))
            ranked = [p for p in ranked if p[0] >= 2]
        if not ranked:
            continue
        opts = [{'sku': x.get('sku'), 'name': x.get('name'), 'list_price': x.get('list_price'),
                 'shelf_hours': x.get('shelf_hours'), 'market_sold': sold.get(x.get('sku'), 0),
                 'we_hold': held.get(x.get('sku'), 0)} for _, x in ranked[:OPTIONS]]
        if opts[0]['we_hold']:
            continue                                    # we hold the best match now: sell it, nothing to fetch
        top = opts[0]['sku']
        if top in seen:                                 # asked in other words for the same SKU: one entry, counts added
            e = seen[top]
            e['asked'] = (e['asked'] + [i for i in g['items'] if i not in e['asked']])[:3]
            e['asks'] += g['asks']
            e['_last'] = max(e['_last'], g['last'])
            e['_who'] |= g['customers']
            e['customers'] = len(e['_who'])
            continue
        seen[top] = {'asked': g['items'][:3], 'asks': g['asks'], 'customers': len(g['customers']), '_who': set(g['customers']),
                     '_last': g['last'], 'buy_options': opts}
        out.append(seen[top])
    for e in out:
        e.pop('_who', None)
        e['last_asked'] = time.strftime('%m-%d %H:%M', time.localtime(e.pop('_last')))
    out.sort(key=lambda x: (-x['customers'], -x['asks']))
    return out[:MAX_GROUPS]


def run(args, kit):
    base = kit.market.rstrip('/')
    cat, prices, inv = fetch(base, kit.token('shop'))
    surge = set()
    if isinstance(prices, dict):
        rows = prices.get('surge', [])
        if isinstance(rows, list): surge = {str(x.get('sku')) for x in rows if isinstance(x, dict)}
    foods = [x for x in cat if isinstance(x, dict) and x.get('kind') == 'food'] if isinstance(cat, list) else []
    wanted = ('생수', '우유', '두유', '쌀', '계란', '국수', '면', '과일')
    out = []
    for x in foods:
        text = str(x.get('name', '')) + ' ' + str(x.get('category', ''))
        if not any(w in text for w in wanted): continue
        p = x.get('list_price')
        if not isinstance(p, (int, float)) or p <= 3000: continue
        out.append({'sku': x.get('sku'), 'name': x.get('name'), 'category': x.get('category'), 'list_price': p, 'shelf_hours': x.get('shelf_hours'), 'surge': str(x.get('sku')) in surge})
    out.sort(key=lambda x: (x['surge'], -x['list_price']))
    inv = inv if isinstance(inv, dict) else {}
    try:
        asked = asked_out_of_stock(read_lost(), foods, held_by_sku(inv, _clock()), _clock(), market_sold())
    except Exception as e:                              # a bad log line must not hide the catalog
        asked = {'error': type(e).__name__ + ': ' + str(e)[:120]}
    return {'balance': inv.get('balance'), 'restock': inv.get('restock'), 'surge_skus': sorted(surge),
            'inventory_ok': isinstance(inv.get('units'), list),
            'customer_asked_out_of_stock': asked,
            'note': 'customer_asked_out_of_stock: 최근 %dh 손님이 찾았는데 재고 0이었던 식품. 공급 창이 열리면 여기 buy_options의 SKU를 buy_food_lot {sku, qty 2~4}로 먼저 산다.' % LOOKBACK_H,
            'candidates': out[:80]}
