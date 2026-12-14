import httpx, json, os, statistics, time

BANNED = ('갈비탕', '귀리', '카라멜', '두부 8', '두부8', '8팩')
ORDER_QUEUE_FILE = 'restock_order_queue.json'
OWNER_ORDER_FILE = 'restock_owner_orders.json'
PRED_DEMAND_FILE = os.path.join('app', 'market-control', 'predicted_demand.json')


def rows_of(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ('entries', 'ledger', 'items', 'data', 'results'):
            if isinstance(data.get(k), list):
                return data[k]
    return []


def settle_fields(row):
    data = row.get('data', {}) if isinstance(row, dict) else {}
    if not isinstance(data, dict):
        data = {}
    sku = data.get('sku') or row.get('sku') or data.get('product_sku')
    price = data.get('price') or data.get('amount') or row.get('price') or row.get('amount')
    return sku, price


def median(values):
    vals = sorted(values)
    if not vals:
        return None
    return int(statistics.median(vals))


def _load_json_safe(path, default):
    try:
        if os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                return json.load(f)
    except Exception:
        pass
    return default


def _queue_orders(path):
    doc = _load_json_safe(path, {})
    orders = doc.get('orders') if isinstance(doc, dict) else doc
    return orders if isinstance(orders, list) else []


def _priority_orders():
    # Written only by the owner. Automatic sync and miniapp keep their own queue.
    owner = _load_json_safe(OWNER_ORDER_FILE, {})
    owner_orders = owner.get('orders') if isinstance(owner, dict) else []
    blocked = owner.get('excluded_skus') if isinstance(owner, dict) else []
    excluded_skus = {sku for sku in blocked if isinstance(sku, str)} if isinstance(blocked, list) else set()
    pinned = {}
    for order in owner_orders if isinstance(owner_orders, list) else []:
        if not isinstance(order, dict) or order.get('source') != 'owner' or order.get('pinned') is not True:
            continue
        sku = str(order.get('sku') or '').strip()
        qty = order.get('qty')
        if sku and sku not in excluded_skus and type(qty) is int and 1 <= qty <= 3:
            pinned.setdefault(sku, order)
    return [(order, True) for order in pinned.values()] + [
        (order, False) for order in _queue_orders(ORDER_QUEUE_FILE)
        if isinstance(order, dict) and str(order.get('sku') or '').strip() not in (pinned.keys() | excluded_skus)
    ]


def run(args, kit):
    p = _load_json_safe('policy.json', {})
    if isinstance(p, dict) and p.get("allow_restock") is False:
        return {"ok": False, "blocked": "allow_restock=false", "message": '사장님이 사입을 꺼 두었습니다. 다시 켜질 때까지 supply_stock·restock 관련 조회를 하지 말고 손님 응대와 판매에 집중하세요.'}
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    out = {
        'owner_approved_orders': [],
        'predicted_goods_blueocean': [],
        'predicted_food_top8': [],
        'sales_rank': [],
        'recommended_restock': [],
        'excluded': [],
    }
    try:
        with httpx.Client(timeout=15) as c:
            ledger_r = c.get(base + '/api/ledger?after=-500', headers=headers)
            catalog_r = c.get(base + '/api/catalog')
            restock_r = c.get(base + '/api/restock')
            inv_r = c.get(base + '/api/inventory', headers=headers)
        ledger = rows_of(ledger_r.json()) if ledger_r.is_success else []
        catalog = rows_of(catalog_r.json()) if catalog_r.is_success else []
        restock = restock_r.json() if restock_r.is_success else {'status': restock_r.status_code}
        inventory = inv_r.json() if inv_r.is_success else {'status': inv_r.status_code}

        # Count current owned stock per SKU
        owned = {}
        if isinstance(inventory, dict):
            for u in (inventory.get('units') or []):
                if isinstance(u, dict) and u.get('sku'):
                    s = str(u['sku'])
                    owned[s] = owned.get(s, 0) + 1

        catalog_by_sku = {str(x.get('sku')): x for x in catalog if isinstance(x, dict) and x.get('sku')}

        # 1. Owner-pinned items precede the existing Ops/automatic queue.
        pending_orders = []
        for o, owner_pinned in _priority_orders():
            if not isinstance(o, dict) or not o.get('sku'):
                continue
            sku = str(o['sku']).strip()
            target_qty = max(1, min(int(o.get('qty') or 1), 3))
            cur_qty = owned.get(sku, 0)
            needed = max(0, target_qty - cur_qty)
            if needed <= 0:
                continue
            item = catalog_by_sku.get(sku, {})
            pending_orders.append({
                'sku': sku,
                'name': item.get('name') or o.get('name') or sku,
                'kind': item.get('kind'),
                'list_price': item.get('list_price'),
                'current_qty': cur_qty,
                'target_qty': target_qty,
                'buy_qty': needed,
                **({'source': 'owner', 'pinned': True} if owner_pinned else {}),
                'note': str(o.get('note') or '운영 담당 사입 지시 — 입고창 개방 시 최우선 supply_stock 실행'),
            })
        out['owner_approved_orders'] = pending_orders

        # 2. Priority #2: Predicted demand (resident guide + catalog-map + radar)
        pdoc = _load_json_safe(PRED_DEMAND_FILE, {})
        if isinstance(pdoc, dict):
            out['predicted_goods_blueocean'] = [
                {
                    'sku': x['sku'], 'name': x['name'], 'list_price': x.get('list_price'),
                    'expected_unit_profit_6h': x.get('expected_unit_profit_6h'),
                    'live_in_town_buyers': x.get('live_in_town_buyers'),
                    'competing_shops': x.get('competing_shops'),
                    'our_qty': owned.get(x['sku'], 0),
                    'suggested_qty': 1 if owned.get(x['sku'], 0) == 0 else 0,
                }
                for x in (pdoc.get('top_goods_candidates') or [])[:6]
                if owned.get(x['sku'], 0) == 0
            ]
            out['predicted_food_top8'] = [
                {
                    'sku': x['sku'], 'name': x['name'], 'shelf_hours': x.get('shelf_hours'),
                    'live_in_town_buyers': x.get('live_in_town_buyers'),
                    'competing_shops': x.get('competing_shops'),
                    'our_qty': owned.get(x['sku'], 0),
                    'suggested_qty': max(0, 2 - owned.get(x['sku'], 0)),
                }
                for x in (pdoc.get('top_food_candidates') or [])[:8]
            ]

        # 3. Recent ledger settles rank
        by_sku = {}
        for row in ledger:
            if not isinstance(row, dict) or row.get('kind') != 'settle':
                continue
            sku, price = settle_fields(row)
            if not sku:
                continue
            rec = by_sku.setdefault(str(sku), {'count': 0, 'prices': []})
            rec['count'] += 1
            try:
                if price is not None:
                    rec['prices'].append(int(price))
            except (TypeError, ValueError):
                pass
        ranked = []
        for sku, rec in by_sku.items():
            item = catalog_by_sku.get(sku, {})
            name = item.get('name') or item.get('title') or sku
            ranked.append({'sku': sku, 'name': name, 'settles': rec['count'], 'median_settled_price': median(rec['prices']), 'shelf_hours': item.get('shelf_hours')})
        ranked.sort(key=lambda x: (-x['settles'], x['sku']))
        out['sales_rank'] = ranked[:15]
        for item in ranked:
            name = str(item['name'])
            shelf = item.get('shelf_hours')
            if any(x in name for x in BANNED):
                out['excluded'].append({'sku': item['sku'], 'name': name, 'reason': '저회전 고가·묶음 재입고 제외'})
                continue
            if not isinstance(shelf, (int, float)) or not 96 <= shelf <= 720:
                continue
            out['recommended_restock'].append({
                'sku': item['sku'], 'name': name, 'shelf_hours': shelf,
                'recent_settles': item['settles'], 'median_settled_price': item['median_settled_price'],
                'suggested_qty': 2 if item['settles'] >= 2 else 1,
                'pricing_reference_credits': item['median_settled_price'],
            })
            if len(out['recommended_restock']) >= 10:
                break
        try:
            with open('policy.json', encoding='utf-8') as _pf:
                _p = json.load(_pf)
            out['policy'] = {k: _p.get(k) for k in ('allow_restock', 'cash_floor_credits', 'max_units_per_sku', 'max_total_goods_units', 'a_margin_pct', 'b_margin_pct', 'c_margin_pct', 'updated_at')}
        except Exception:
            out['policy'] = None
        out['restock_window'] = restock
        out['inventory'] = {k: inventory.get(k) for k in ('balance', 'units', 'restock', 'storage_due_with_next_lot')} if isinstance(inventory, dict) else inventory
        return out
    except Exception as exc:
        return {'error': str(exc), 'partial': out}
