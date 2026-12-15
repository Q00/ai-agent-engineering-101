import json, time
import httpx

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
            json.dump(out, f, ensure_ascii=False)
    except Exception as e:
        out['save_error'] = str(e)
    return out
