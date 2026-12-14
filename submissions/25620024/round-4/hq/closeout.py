"""12-14 close (owner '승인' 12-09, hq/closeout_plan.md). The stage comes from data/closeout.json and the clock, with the same
functions the price and shelf tools use (tools/price/logic.py). marketing_prices.py calls caps() on every plan; supply refuses
above plan['closeout_max'] and stops at buy_stop; shelf marks down and stops quoting.

  python3 hq/closeout.py --dir <round-4> --dry-run [--day 12-09]   # prints each step's effect on today's shelf and plan, changes nothing
"""
import argparse, collections, datetime as dt, json, math, sys, time
from pathlib import Path

KST = dt.timezone(dt.timedelta(hours=9))


def price_fns(root):
    import types
    sys.modules.setdefault('httpx', types.ModuleType('httpx'))   # cron's python3 has no httpx; the closeout functions do not use it
    g = {'__name__': 'price_logic'}
    exec(compile((Path(root) / 'tools' / 'price' / 'logic.py').read_text(encoding='utf-8'), 'price', 'exec'), g)
    return g


LATE_FROM, LATE, LATE_CREDITS = 1797249600, {'G08f8a849': 1, 'Gab7c8b3d': 1, 'G159be1f8': 1}, 20000   # 21:00 KST; 21:3x diagnosis: one each, replaces 2/1
CORE, CORE_WINDOW = ('G08f8a849', 'G3c4127d8', 'G159be1f8', 'Gab7c8b3d'), 35000   # rice 5kg, rice 2kg, 총각김치, eggs; ends with buy_stop 21:00


def caps(plan, our_sales, stock, now, cfg, fns):
    """18:00-21:00: per SKU at most (its last 6 h sales an hour x hours to the close x cap_ratio) - what is on the shelf."""
    st = fns['closeout_stage'](cfg, now)
    if st['buy'] != 'cap' or not st.get('end'): return plan
    hours = max(0.0, (float(st['end']) - now) / 3600)
    sold6 = collections.Counter(s.get('sku') for s in our_sales if float(s.get('ts') or 0) > now - 6 * 3600)
    have = lambda k: int(stock.get(k) or 0) if not isinstance(stock.get(k), (list, dict)) else len(stock.get(k))
    skus = {i['sku'] for i in plan.get('items') or []} | {i['sku'] for i in plan.get('backup') or []}
    ratio = lambda k: 1.0 if k in CORE else st['cap_ratio']   # 12-14 18:4x (owner '네, 풀어', via diagnosis): 6 h sales hold the 12:13-14:52 stop
    plan['closeout_max'] = {k: max(0, int(sold6[k] / 6 * hours * ratio(k)) - have(k)) for k in skus}
    # same approval: the four may spend up to CORE_WINDOW in a window (supply adds window_extra to max_window_credits); others as before
    for i in plan.get('items') or []:
        if i['sku'] in CORE:
            i['window_extra'] = max(int(i.get('window_extra') or 0), CORE_WINDOW - int(plan.get('max_window_credits') or 0))
    # 12-14 21:3x (owner '몇개만', '진짜 조금만', via diagnosis): past the old 21:00 stop only rice 5kg (<=2) and 취나물 (<=1), 20,000 in all
    if now >= LATE_FROM:
        seen = set()                                                     # one line per SKU (eggs can come twice)
        plan['items'] = [dict(i, qty=min(int(i['qty']), LATE[i['sku']]), want=min(int(i.get('want') or i['qty']), LATE[i['sku']]), window_extra=0)
                         for i in plan.get('items') or [] if i['sku'] in LATE and not (i['sku'] in seen or seen.add(i['sku']))]
        plan['backup'] = []
        plan['closeout_max'] = dict(plan['closeout_max'], **LATE)
        plan['max_total_credits'] = plan['max_window_credits'] = LATE_CREDITS
    return plan


def apply(root, plan, our_sales, stock, now):
    """marketing_prices.py, every plan: adds closeout_max between buy_cap and buy_stop; otherwise the plan is unchanged."""
    cfg = json.loads((Path(root) / 'data' / 'closeout.json').read_text(encoding='utf-8'))
    try:
        return caps(plan, our_sales, stock, now, cfg, price_fns(root))
    except Exception:
        t = cfg.get('at') or {}
        if cfg.get('enabled') and t.get('buy_cap', 9e18) <= now < t.get('buy_stop', 0): plan['closeout_max'] = {}   # cap unknown in the cap hours: buy nothing
        raise


def _test():
    fns = {'closeout_stage': lambda c, n: {'buy': 'cap', 'end': 6 * 3600 + 1000, 'cap_ratio': 0.7, 'factor': 1, 'quotes': True}}
    p = caps({'items': [{'sku': 'egg'}, {'sku': 'tea'}], 'backup': [{'sku': 'rice'}]}, [{'sku': 'egg', 'ts': 900}] * 12 + [{'sku': 'tea', 'ts': 900}],
             {'egg': 2}, 1000, {}, fns)
    assert p['closeout_max'] == {'egg': 6, 'tea': 0, 'rice': 0}, p['closeout_max']   # 12/6 x 6 h x 0.7 = 8.4 -> 8 - 2 on shelf
    q = caps({'items': [{'sku': 'Gab7c8b3d'}, {'sku': 'tea'}], 'max_window_credits': 20000}, [{'sku': 'Gab7c8b3d', 'ts': 900}] * 12, {'Gab7c8b3d': 2}, 1000, {}, fns)
    r = caps({'items': [{'sku': 'G08f8a849', 'qty': 3}, {'sku': 'Gab7c8b3d', 'qty': 2}, {'sku': 'Gab7c8b3d', 'qty': 2}], 'max_window_credits': 30000}, [], {}, LATE_FROM + 60, {}, fns)
    assert [(i['sku'], i['qty']) for i in r['items']] == [('G08f8a849', 1), ('Gab7c8b3d', 1)] and r['max_total_credits'] == 20000 and r['closeout_max']['G08f8a849'] == 1
    assert q['closeout_max']['Gab7c8b3d'] == 10 and q['items'][0]['window_extra'] == 15000 and 'window_extra' not in q['items'][1]   # ratio 1.0: 12 - 2


_test()


def dry_run(root, day, market='https://market.ourolabs.ai', name='아마-ZONE'):
    """Today's shelf, plan and sales run through each step of the close, with the schedule moved to `day`. Writes nothing."""
    import urllib.request
    root = Path(root); fns = price_fns(root)
    cfg = json.loads((root / 'data' / 'closeout.json').read_text(encoding='utf-8'))
    mo, d = map(int, day.split('-'))
    shift = int(dt.datetime(2026, mo, d, tzinfo=KST).timestamp()) - int(dt.datetime(2026, 12, 14, tzinfo=KST).timestamp())
    sim = dict(cfg, at={k: v + shift for k, v in cfg['at'].items()}, markdown=[[t + shift, f] for t, f in cfg['markdown']])
    ms = json.loads((root / 'hq' / 'market_state.json').read_text(encoding='utf-8'))
    ours = [s for s in ms.get('sales') or [] if (ms.get('shops') or {}).get(s.get('shop')) == name]
    req = urllib.request.Request(market + '/api/shops', headers={'user-agent': 'amazone-hq-closeout-dry'})
    with urllib.request.urlopen(req, timeout=60) as r: shops = json.load(r)['shops']
    stock = next((x.get('stock') or {} for x in shops if x['name'] == name), {})
    plan = json.loads((root / 'data' / 'buy_plan.json').read_text(encoding='utf-8'))
    quotes = [json.loads(l) for l in (root / 'data' / 'book.jsonl').read_text(encoding='utf-8').splitlines()[-8000:] if '"type": "quote"' in l]
    cost = {}
    for q in quotes: cost[q.get('sku')] = q.get('cost')               # the latest unit cost quoted for each SKU
    live = json.loads((root / 'app' / 'live.json').read_text(encoding='utf-8'))
    prod = json.loads((root / 'data' / 'products.json').read_text(encoding='utf-8'))
    paid = {str(v.get('name')): (v.get('ours') or {}).get('paid_avg') for v in (prod.get('products') or {}).values() if (v.get('ours') or {}).get('paid_avg')}
    print(f"dry run, schedule moved to {day} (no file, price or purchase is changed). our sales in market_state: {len(ours)}, shelf SKUs: {sum(1 for v in stock.values() if v)}")
    for hm in ('17:59', '18:00', '20:00', '21:00', '21:30', '22:30', '23:30'):
        h, m = map(int, hm.split(':')); at = int(dt.datetime(2026, mo, d, h, m, tzinfo=KST).timestamp())
        st = fns['closeout_stage'](sim, at)
        print(f"\n[{day} {hm}] buy={st['buy']} markdown={st['factor']} quotes={'on' if st['quotes'] else 'OFF: shelf() returns no lines'}")
        if st['buy'] == 'stop': print("  supply: returns '마감: 12-14 21:00 이후 매입 중지' before any quote")
        if st['buy'] == 'cap':
            now = time.time(); left = float(st['end']) - at        # last 6 h of our real sales, with that many hours left
            f2 = {'closeout_stage': lambda c, n: dict(st, end=now + left)}
            p = caps(json.loads(json.dumps(plan)), ours, stock, now, sim, f2)
            print(f"  {left / 3600:.1f} h to the close; plan has {len(plan.get('items') or [])} lines + {len(plan.get('backup') or [])} backup")
            for k, v in sorted(p['closeout_max'].items(), key=lambda kv: -kv[1]):
                print(f"  {k}: sold 6h {sum(1 for s in ours if s.get('sku') == k and float(s.get('ts') or 0) > now - 6 * 3600)}, shelf {stock.get(k) or 0}, may buy {v}")
        if st['factor'] < 1 and st['quotes']:
            for x in live.get('stock') or []:
                c = paid.get(str(x.get('name')))   # shortcut: the SKU's average paid (data/products.json); the live shelf uses each unit's own cost
                if not c: print(f"  {str(x['name'])[:22]} {x['grade']} {int(x['price']):,}: no paid cost in products.json, unchanged here"); continue
                new = fns['closeout_markdown'](int(x['price']), int(c), st['factor'])
                print(f"  {str(x['name'])[:22]} {x['grade']} {int(x['price']):,} -> {new:,} (paid avg {int(c):,}, floor {fns['closeout_floor'](int(c)):,})")


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--dir', required=True); ap.add_argument('--dry-run', action='store_true'); ap.add_argument('--day', default=None)
    a = ap.parse_args()
    if a.dry_run: dry_run(a.dir, a.day or dt.datetime.now(KST).strftime('%m-%d'))
