import json

PRICES = 'prices.json'
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3}

def run(args, kit):
    try:
        with open(PRICES, encoding='utf-8') as f:
            p = json.load(f)
        if not isinstance(p, dict):
            p = dict(DEFAULTS)
    except Exception:
        p = dict(DEFAULTS)
    ov = p.get('override') if isinstance(p.get('override'), dict) else {}
    for sku, v in (args.get('override') or {}).items():
        if v is None:
            ov.pop(sku, None)
        elif isinstance(v, (int, float)) and v > 0:
            ov[sku] = int(v)
    p['override'] = ov
    for g, v in (args.get('grades') or {}).items():
        if g in ('A', 'B', 'C') and isinstance(v, (int, float)) and 0.3 <= v <= 1.0:
            p[g] = float(v)
    with open(PRICES, 'w', encoding='utf-8') as f:
        json.dump(p, f, ensure_ascii=False)
    return {'ok': True, 'prices': p}
