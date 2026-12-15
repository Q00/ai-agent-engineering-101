import json, time
import httpx

def _ascii(x):
    if isinstance(x, str):
        return x.encode('unicode_escape').decode('ascii')
    if isinstance(x, list):
        return [_ascii(v) for v in x]
    if isinstance(x, dict):
        return {(_ascii(k) if isinstance(k, str) else k): _ascii(v) for k, v in x.items()}
    return x

def run(args, kit):
    base = kit.market.rstrip('/')
    out = {'ts': int(time.time())}
    full = {}
    with httpx.Client(timeout=20) as c:
        for key, path in (('demand', '/api/demand'), ('restock', '/api/restock'), ('surge', '/api/supply-prices')):
            try:
                r = c.get(base + path)
                full[key] = r.json() if r.status_code == 200 else {'status': r.status_code}
            except Exception as e:
                full[key] = {'error': str(e)}
    try:
        with open('signals.json', 'w', encoding='utf-8') as f:
            json.dump(dict(full, ts=out['ts']), f, ensure_ascii=True)
    except Exception as e:
        out['save_error'] = str(e)
    out['restock'] = full.get('restock')
    out['surge'] = full.get('surge')
    d = full.get('demand')
    rows = d if isinstance(d, list) else (d.get('demand', []) if isinstance(d, dict) else [])
    rows = sorted([r for r in rows if isinstance(r, dict)], key=lambda r: -(r.get('skus') or 0))[:10]
    out['demand_top'] = [{'item': r.get('item'), 'skus': r.get('skus'), 'median_price': r.get('median_price'), 'kind': r.get('kind')} for r in rows]
    return _ascii(out)
