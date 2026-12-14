import time, httpx

def run(args, kit):
    s = args.get('samples')
    if not s:
        s = []
        h = {'authorization': 'Bearer ' + kit.token('shop')}
        for i in range(5):
            t0 = time.time()
            r = httpx.get(kit.market + '/api/restock', headers=h, timeout=8)
            t1 = time.time()
            r.raise_for_status()
            s.append([t0, float(r.json()['now']), t1])
            if i < 4:
                time.sleep(1)
    rows = [{'local_minus_market': round((a + c) / 2 - n, 2), 'round_trip': round(c - a, 2), 'market_now': n} for a, n, c in s]
    d = sorted(x['local_minus_market'] for x in rows)
    return {'median': d[len(d) // 2], 'min': d[0], 'max': d[-1], 'rows': rows}
