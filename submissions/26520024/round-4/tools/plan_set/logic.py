import json

MAX_QTY = 4
MAX_SKUS = 5
PLAN_PATH = 'plan.json'


def save_plan(plan):
    with open(PLAN_PATH, 'w', encoding='utf-8') as f:
        json.dump(plan, f, ensure_ascii=False)


def normalize(raw):
    dropped = []
    order = []
    totals = {}
    for e in raw:
        if not isinstance(e, dict):
            dropped.append({'entry': str(e)[:60], 'reason': 'not_object'})
            continue
        sku = e.get('sku')
        qty = e.get('qty')
        if not isinstance(sku, str) or not sku.strip():
            dropped.append({'entry': str(e)[:60], 'reason': 'bad_sku'})
            continue
        if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
            dropped.append({'entry': str(e)[:60], 'reason': 'bad_qty'})
            continue
        sku = sku.strip()
        if sku in totals:
            dropped.append({'entry': sku, 'reason': 'duplicate_merged'})
        else:
            if len(order) >= MAX_SKUS:
                dropped.append({'entry': sku, 'reason': 'over_5_skus'})
                continue
            order.append(sku)
            totals[sku] = 0
        totals[sku] += qty
    plan = [{'sku': s, 'qty': max(1, min(MAX_QTY, totals[s]))} for s in order]
    return plan, dropped


def run(args, kit):
    args = args or {}
    raw = args.get('plan')
    if raw is None:
        return {'ok': False, 'error': 'plan is required: pass [{sku, qty}] from [team books] proven sellers, or [] to stop buying'}
    if not isinstance(raw, list):
        return {'ok': False, 'error': 'plan must be a list'}
    plan, dropped = normalize(raw)
    try:
        save_plan(plan)
    except Exception as e:
        return {'ok': False, 'error': 'write failed: %s' % e, 'plan': plan}
    return {'ok': True, 'plan': plan, 'units': sum(p['qty'] for p in plan), 'dropped': dropped[:20]}
