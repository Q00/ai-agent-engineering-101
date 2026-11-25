"""sales (리뷰·VIP): our settled sales from the public ledger (every URL this shop has had) and the regulars' discount.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_sales = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())



def is_ours(d, name, url):
    """url: our card URL, or every URL we have had (a restarted tunnel gets a new one; settles keep the old)."""
    s = str((d or {}).get('shop', '')).rstrip('/')
    urls = [url] if isinstance(url, str) or url is None else list(url)
    return bool(s) and s in [str(name)] + [str(u or '').rstrip('/') for u in urls]


def settled_count(kit):
    """Our settled sales so far, from the public ledger. v18 compared the shop URL with the shop name and always
    counted 0; v19-v21 knew only today's URL, so a sale made before a tunnel restart was missed. The ledger's join
    entries give every URL this shop has had. Count, URLs and ledger position are kept in data/settle_state.json."""
    p = 'data/settle_state.json'
    try: st = json.load(open(p, encoding='utf-8'))
    except Exception: st = {}
    if st.get('v') != 4: st = {'v': 4, 'after': 3500, 'count': 0, 'urls': [], 'buyers': {}, 'revenue': 0, 'sales': []}   # v4 keeps the sales too
    urls = set(st['urls']) | {str(getattr(kit, 'shop_url', '') or '').rstrip('/')}
    try:
        for _ in range(8):
            r = httpx.get(kit.market.rstrip('/') + '/api/ledger', params={'after': st['after']}, timeout=8)
            if r.status_code != 200: return None
            e = r.json()
            e = e if isinstance(e, list) else e.get('entries') if isinstance(e, dict) else None
            if not isinstance(e, list): return None
            if not e: break
            for x in e:
                if not isinstance(x, dict) or not isinstance(x.get('data'), dict): continue
                if x.get('kind') == 'join' and x['data'].get('name') == kit.name and x['data'].get('url'):
                    urls.add(str(x['data']['url']).rstrip('/'))
                elif x.get('kind') == 'settle' and is_ours(x['data'], kit.name, urls):
                    st['count'] += 1
                    b = str(x['data'].get('buyer') or '')
                    if b: st['buyers'][b] = st['buyers'].get(b, 0) + 1
                    st['revenue'] += int(x['data'].get('amount') or 0)
                    st['sales'] = (st['sales'] + [{'ts': x.get('ts'), 'buyer': b, 'name': str(x['data'].get('name') or '')[:30],
                                                   'grade': x['data'].get('grade'), 'amount': x['data'].get('amount')}])[-600:]
            st['after'] = e[-1]['seq']
            if len(e) < 500: break
        st['urls'] = sorted(u for u in urls if u)
        with open(p, 'w', encoding='utf-8') as f: f.write(json.dumps(st))
        return int(st['count'])
    except Exception:
        return None


def regular_pct(name):
    """Policy: 3% for a customer who bought here before, 5% from the third purchase on. The name is what the customer
    says it is (unverified), so this stays small."""
    try: n = int(json.load(open('data/settle_state.json', encoding='utf-8')).get('buyers', {}).get(str(name), 0))
    except Exception: n = 0
    return (5 if n >= 2 else 3 if n == 1 else 0), n


def run(args, kit):
    pct, n = regular_pct(str(args.get('customer', '')))
    return {'ok': True, 'purchases': n, 'regular_discount_pct': pct}
