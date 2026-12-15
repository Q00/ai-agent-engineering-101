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
    with httpx.Client(timeout=20) as c:
        for key, path in (('demand', '/api/demand'), ('restock', '/api/restock'), ('surge', '/api/supply-prices')):
            try:
                r = c.get(base + path)
                out[key] = r.json() if r.status_code == 200 else {'status': r.status_code}
            except Exception as e:
                out[key] = {'error': str(e)}
    try:
        with open('signals.json', 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=True)
    except Exception as e:
        out['save_error'] = str(e)
    return _ascii(out)
