import json, os
CK = 'checkouts.json'

def _load():
    if not os.path.exists(CK):
        return []
    with open(CK, encoding='utf-8') as f:
        d = json.load(f)
    if isinstance(d, list):
        return d
    if isinstance(d, dict) and isinstance(d.get('checkouts'), list):
        return d['checkouts']
    if isinstance(d, dict):
        out = []
        for k, v in d.items():
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault('checkout_id', k)
                out.append(v)
        return out
    return []

def run(args, kit):
    unit = str(args.get('unit') or '').strip()
    sku = str(args.get('sku') or '').strip()
    recs = _load()
    counts = {}
    for r in recs:
        s = str(r.get('status'))
        counts[s] = counts.get(s, 0) + 1
    hits = []
    for r in recs:
        if (unit and r.get('unit') == unit) or (sku and r.get('sku') == sku):
            hits.append({'checkout_id': r.get('checkout_id'), 'unit': r.get('unit'), 'sku': r.get('sku'), 'status': r.get('status'), 'iat': r.get('iat'), 'order': r.get('order'), 'tx_hash': r.get('tx_hash')})
    return {'total': len(recs), 'status_counts': counts, 'hits': hits}
