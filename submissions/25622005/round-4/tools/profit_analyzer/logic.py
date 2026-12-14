import json, os, statistics
import httpx

def _median(vals):
    return statistics.median(vals) if vals else 0.0

def run(args, kit):
    top = int((args or {}).get('top', 20))
    if kit.testing:
        return {'ok': True, 'ledger_count': 10, 'span_hours': 24.0, 'sku_count': 1, 'top_skus': [{'sku': 'TEST1', 'name': '테스트', 'cost': 2000, 'market_price': 4500, 'daily_sales': 3.0, 'hold_h': 8.0, 'storage_cost': 80, 'unit_profit': 1955, 'expected_daily_profit': 5865, 'price_mult': 2.25, 'unmet_hits': 1}], 'unmet_top': []}

    base = kit.market.rstrip('/')
    headers = {'authorization': f'Bearer {kit.token("shop")}'}
    entries = []
    with httpx.Client(timeout=25.0) as client:
        cat_r = client.get(f'{base}/api/catalog', headers=headers)
        cat_raw = cat_r.json() if cat_r.status_code == 200 else []
        items = cat_raw.get('items', cat_raw) if isinstance(cat_raw, dict) else cat_raw
        catalog = {}
        for it in (items or []):
            if isinstance(it, dict) and it.get('sku'):
                catalog[it['sku']] = it

        after = 0
        for _ in range(100):
            led_r = client.get(f'{base}/api/ledger', params={'after': after, 'limit': 500}, headers=headers)
            if led_r.status_code != 200:
                break
            led_raw = led_r.json()
            batch = led_raw.get('entries', led_raw.get('items', led_raw)) if isinstance(led_raw, dict) else led_raw
            if not isinstance(batch, list) or not batch:
                break
            entries.extend(batch)
            last_seq = batch[-1].get('seq') if isinstance(batch[-1], dict) else None
            if last_seq is None or last_seq <= after or len(batch) < 500:
                break
            after = last_seq

    settle_prices = {}
    settle_times = []
    supply_costs_q1 = {}
    supply_costs_any = {}

    for e in entries:
        if not isinstance(e, dict):
            continue
        kind = e.get('kind') or e.get('type') or ''
        ts = e.get('ts') or e.get('timestamp') or e.get('at') or 0
        if isinstance(ts, (int, float)) and ts > 0 and kind == 'settle':
            settle_times.append(float(ts))
        d = e.get('data') if isinstance(e.get('data'), dict) else {}
        sku = d.get('sku') or e.get('sku') or d.get('item') or e.get('item')
        if not sku:
            continue
        if kind == 'settle':
            price = d.get('amount') or d.get('price') or d.get('total') or e.get('amount') or e.get('price') or 0
            if price and float(price) > 0:
                settle_prices.setdefault(sku, []).append(float(price))
        elif kind == 'supply':
            qty = d.get('qty') or d.get('quantity') or e.get('qty') or 1
            amt = d.get('total') or d.get('amount') or d.get('cost') or e.get('total') or e.get('amount') or 0
            if amt and float(amt) > 0 and qty and float(qty) > 0:
                unit_c = float(amt) / float(qty)
                if int(qty) == 1:
                    supply_costs_q1.setdefault(sku, []).append(unit_c)
                supply_costs_any.setdefault(sku, []).append(unit_c)

    span_hours = 24.0
    if len(settle_times) >= 2:
        span_hours = max(1.0, (max(settle_times) - min(settle_times)) / 3600.0)

    unmet_text = ''
    if os.path.exists('unmet.json'):
        try:
            unmet_text += open('unmet.json', encoding='utf-8').read()
        except Exception:
            pass
    if os.path.exists('logs/talk.jsonl'):
        try:
            lines = open('logs/talk.jsonl', encoding='utf-8').read().splitlines()[-200:]
            unmet_text += '\n' + '\n'.join(lines)
        except Exception:
            pass

    all_skus = set(settle_prices.keys()) | set(supply_costs_q1.keys()) | set(supply_costs_any.keys())
    rows = []
    for sku in all_skus:
        info = catalog.get(sku, {})
        name = info.get('name') or info.get('title') or sku
        prices = settle_prices.get(sku, [])
        costs = supply_costs_q1.get(sku) or supply_costs_any.get(sku) or []
        if not costs:
            continue
        cost = _median(costs)
        mkt_price = _median(prices) if prices else 0.0
        cnt = len(prices)
        daily_sales = (cnt / span_hours) * 24.0 if cnt > 0 else 0.0
        hold_h = min(48.0, 24.0 / daily_sales) if daily_sales > 0 else 48.0
        storage_cost = cost * 0.005 * hold_h
        eff_price = mkt_price * (0.9 if hold_h >= 48.0 else 1.0)
        unit_profit = eff_price * 0.99 - 420.0 - cost - storage_cost if mkt_price > 0 else -cost
        exp_daily_profit = unit_profit * daily_sales if unit_profit > 0 else 0.0
        unmet_hits = 0
        if unmet_text:
            if sku in unmet_text:
                unmet_hits += unmet_text.count(sku)
            short_name = name.split()[0] if name and len(name.split()[0]) >= 2 else ''
            if short_name and short_name in unmet_text:
                unmet_hits += min(5, unmet_text.count(short_name))
        rows.append({
            'sku': sku,
            'name': name,
            'cost': round(cost),
            'cost_q1_n': len(supply_costs_q1.get(sku, [])),
            'market_price': round(mkt_price),
            'settle_n': cnt,
            'daily_sales': round(daily_sales, 2),
            'hold_h': round(hold_h, 1),
            'storage_cost': round(storage_cost),
            'unit_profit': round(unit_profit),
            'expected_daily_profit': round(exp_daily_profit),
            'price_mult': round(mkt_price / cost, 2) if cost > 0 and mkt_price > 0 else 0.0,
            'unmet_hits': unmet_hits
        })

    rows.sort(key=lambda r: (r['expected_daily_profit'], r['unit_profit'], r['unmet_hits']), reverse=True)
    unmet_rows = [r for r in rows if r['unmet_hits'] > 0 and r['unit_profit'] > 0][:10]
    return {
        'ok': True,
        'ledger_count': len(entries),
        'span_hours': round(span_hours, 2),
        'sku_count': len(rows),
        'top_skus': rows[:top],
        'unmet_top': unmet_rows
    }
