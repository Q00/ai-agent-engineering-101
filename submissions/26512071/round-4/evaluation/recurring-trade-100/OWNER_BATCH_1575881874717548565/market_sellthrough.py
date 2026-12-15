"""ROLLING_SALE r47 (owner chat 2026-12-09 "상위권 사람들 분석" -> "방안 만들어" -> "생필품 매입(B)").
Market sell-through summary from the PUBLIC market ledger (GET /api/ledger?after=<seq>, 500 rows a page), kept incrementally
in one state file. window_post() returns ONE synthetic demand post (negative id, role 'buyer', text clearly marked as the
owner's ledger summary, not a customer) for the auto-buy window, or None. Code only counts; it never picks a SKU, a
quantity or a price: the Market AI still decides all three among the owner-buyable catalog.
Fail-safe: any network/parse problem -> keep the last good state; a state older than STALE_S -> no post (buying then works
exactly as before, on forum posts only)."""
import json, os, statistics, time, urllib.request
from pathlib import Path

MARKET = 'https://market.ourolabs.ai'
STATE = Path(__file__).resolve().parent / 'CONTINUOUS_BUY_STATE' / 'market_sellthrough_state.json'
WINDOW_S = 86400
STALE_S = 7200
MAX_PAGES = 8
PAGE_TIMEOUT_S = 10
BUDGET_S = 25
MIN_SOLD = 10
TOP_N = 10


def _get(after, timeout=PAGE_TIMEOUT_S):
    req = urllib.request.Request(MARKET + '/api/ledger?after=%d' % after, headers={'User-Agent': 'agent-market-shop'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        rows = json.loads(r.read().decode('utf-8'))
    if not isinstance(rows, list):
        raise ValueError('ledger_shape')
    return rows


def load(path=STATE):
    try:
        s = json.loads(Path(path).read_text(encoding='utf-8'))
        if isinstance(s, dict) and type(s.get('cursor')) is int:
            return s
    except (OSError, ValueError):
        pass
    return {'cursor': 0, 'ok_at': 0, 'settles': [], 'supplies': []}


def absorb(state, rows, now):
    """Fold ledger rows into the state (pure). settles: [ts, sku, amount]; supplies: [ts, sku, unit_cost]."""
    for e in rows:
        if not isinstance(e, dict) or type(e.get('seq')) is not int:
            raise ValueError('ledger_row_shape')
        if e['seq'] <= state['cursor']:
            continue
        d, k, ts = e.get('data') or {}, e.get('kind'), e.get('ts') or 0
        if k == 'settle' and isinstance(d.get('sku'), str) and isinstance(d.get('amount'), int) and d['amount'] > 0:
            state['settles'].append([ts, d['sku'], d['amount']])
        elif k == 'supply' and isinstance(d.get('sku'), str) and isinstance(d.get('qty'), int) and d['qty'] > 0 \
                and isinstance(d.get('total'), (int, float)):
            state['supplies'].append([ts, d['sku'], d['total'] / d['qty']])
        state['cursor'] = e['seq']
    cut = now - WINDOW_S
    state['settles'] = [x for x in state['settles'] if x[0] >= cut]
    state['supplies'] = [x for x in state['supplies'] if x[0] >= cut]
    return state


def refresh(path=STATE, now=None, get=_get, clock=time.monotonic):
    now = now or time.time()
    s = load(path)
    t0 = clock()
    try:
        for _ in range(MAX_PAGES):
            if clock() - t0 > BUDGET_S:
                break
            rows = get(s['cursor'])
            absorb(s, rows, now)
            if len(rows) < 500:
                s['ok_at'] = now
                break
    except (OSError, ValueError) as e:
        s['last_error'] = type(e).__name__ + ':' + str(e)[:120]
    tmp = Path(str(path) + '.tmp')
    tmp.write_text(json.dumps(s, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, path)
    return s


def summary(state, catalog):
    """Top sellers among the given (owner-buyable, already r34/r40-filtered) catalog rows, by 24 h sale count."""
    by = {c['sku']: c for c in catalog if isinstance(c, dict) and isinstance(c.get('sku'), str)}
    sold, cost = {}, {}
    for _, sku, amt in state['settles']:
        if sku in by:
            sold.setdefault(sku, []).append(amt)
    for _, sku, unit in state['supplies']:
        if sku in by:
            cost.setdefault(sku, []).append(unit)
    out = []
    for sku, a in sold.items():
        if len(a) < MIN_SOLD or not cost.get(sku):
            continue
        ms, mc = int(statistics.median(a)), int(statistics.median(cost[sku]))
        if ms <= mc:
            continue
        out.append({'sku': sku, 'name': by[sku].get('name'), 'sold_24h': len(a), 'median_sale': ms, 'median_wholesale_unit': mc})
    out.sort(key=lambda x: (-x['sold_24h'], x['sku']))
    return out[:TOP_N]


def window_post(catalog, now=None, path=STATE, get=_get):
    now = now or time.time()
    s = refresh(path, now, get)
    if now - (s.get('ok_at') or 0) > STALE_S:
        return None
    items = summary(s, catalog)
    if not items:
        return None
    lines = ['%s (SKU %s): 24시간 %d건 판매, 판매가 중앙값 %d, 도매 단가 중앙값 %d' % (
        x['name'], x['sku'], x['sold_24h'], x['median_sale'], x['median_wholesale_unit']) for x in items]
    text = ('[가게 주인 집계 · 손님 글 아님 · demand_kind=market_sellthrough] 공개 시장 장부 기준 최근 24시간 동안 '
            '다른 가게들에서 실제로 많이 팔린 품목입니다(우리가 살 수 있는 품목만):\n' + '\n'.join(lines))
    return {'id': -int(now // 60), 'role': 'buyer', 'ts': now, 'text': text, 'source': 'public_ledger_sellthrough_r47',
            'items': items}
