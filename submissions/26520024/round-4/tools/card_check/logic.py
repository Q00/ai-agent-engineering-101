import httpx
from urllib.parse import urlparse


def _host(url):
    try:
        return urlparse(url or '').hostname or ''
    except Exception:
        return ''


def load_shops(kit):
    url = kit.market.rstrip('/') + '/api/shops'
    if 'trycloudflare' in _host(url):
        return None, 'refusing tunnel host'
    try:
        r = httpx.get(url, timeout=8.0)
    except Exception as e:
        return None, 'network: ' + str(e)[:200]
    if r.status_code != 200:
        return None, 'HTTP %s: %s' % (r.status_code, (r.text or '')[:200])
    try:
        return r.json(), None
    except Exception:
        return None, 'body is not JSON'


def _shop_list(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('shops', 'items', 'data', 'results'):
            v = body.get(k)
            if isinstance(v, list):
                return v
            if isinstance(v, dict):
                return [dict(s, id=s.get('id', k2)) if isinstance(s, dict) else s for k2, s in v.items()]
    return []


def _norm(s):
    return ''.join(str(s or '').split()).lower()


def _sku_of(u):
    if not isinstance(u, dict):
        return None
    for k in ('sku', 'item', 'sku_id', 'id'):
        v = u.get(k)
        if isinstance(v, str) and v:
            return v
    return None


def _count_stock(shop):
    by = {}
    total = None
    for k in ('stock', 'inventory', 'units', 'items', 'listings', 'catalog'):
        v = shop.get(k)
        if isinstance(v, list):
            total = 0
            for u in v:
                n = 1
                if isinstance(u, dict):
                    for qk in ('qty', 'count', 'units', 'quantity', 'stock'):
                        q = u.get(qk)
                        if isinstance(q, int) and not isinstance(q, bool):
                            n = q
                            break
                        if isinstance(q, list):
                            n = len(q)
                            break
                sku = _sku_of(u) or '?'
                by[sku] = by.get(sku, 0) + n
                total += n
            break
        if isinstance(v, dict):
            total = 0
            for sku, q in v.items():
                n = q if isinstance(q, int) and not isinstance(q, bool) else (len(q) if isinstance(q, list) else (q.get('qty', q.get('count', 0)) if isinstance(q, dict) else 0))
                n = n if isinstance(n, int) else 0
                by[sku] = by.get(sku, 0) + n
                total += n
            break
        if isinstance(v, int) and not isinstance(v, bool):
            total = v
            break
    if total is None:
        for k in ('stock_count', 'unit_count', 'units_count', 'n_units'):
            v = shop.get(k)
            if isinstance(v, int) and not isinstance(v, bool):
                total = v
                break
    return (total or 0), by


def _reviews(shop):
    for k in ('reviews', 'recent_reviews', 'feedback'):
        v = shop.get(k)
        if isinstance(v, list) and v:
            def key(r):
                if isinstance(r, dict):
                    for t in ('ts', 'at', 'created_at', 'seq', 'time'):
                        x = r.get(t)
                        if isinstance(x, (int, float)):
                            return x
                return 0
            rs = sorted(v, key=key, reverse=True)[:2]
            out = []
            for r in rs:
                if isinstance(r, dict):
                    out.append({k2: (str(r[k2])[:160] if isinstance(r[k2], str) else r[k2]) for k2 in ('stars', 'rating', 'score', 'text', 'comment', 'ts', 'at', 'by', 'buyer') if k2 in r})
                else:
                    out.append(str(r)[:160])
            return out
    return []


def run(args, kit):
    host = _host(getattr(kit, 'shop_url', '') or '')
    try:
        body, err = load_shops(kit)
        if err:
            return {'ok': False, 'listed': False, 'stock': 0, 'error': err, 'shop_url_host': host}
        shops = [s for s in _shop_list(body) if isinstance(s, dict)]
        me = _norm(getattr(kit, 'name', ''))
        try:
            wallet = (kit.address('shop') or '').lower()
        except Exception:
            wallet = ''
        found, how = None, None
        for s in shops:
            if me and _norm(s.get('name') or s.get('shop') or s.get('title')) == me:
                found, how = s, 'name'
                break
        if not found and wallet:
            for s in shops:
                w = str(s.get('wallet') or s.get('address') or '').lower()
                if w and w == wallet:
                    found, how = s, 'wallet'
                    break
        if not found:
            return {'ok': False, 'listed': False, 'stock': 0, 'stock_by_sku': {}, 'reviews': [], 'shop_count': len(shops), 'shop_url_host': host, 'error': 'our shop not in /api/shops' if shops else 'no shops in answer'}
        total, by = _count_stock(found)
        top = dict(sorted(by.items(), key=lambda kv: -kv[1])[:20])
        return {'ok': bool(total > 0), 'listed': True, 'stock': int(total), 'stock_by_sku': top, 'sku_count': len(by), 'reviews': _reviews(found), 'matched_by': how, 'shop_count': len(shops), 'shop_url_host': host}
    except Exception as e:
        return {'ok': False, 'listed': False, 'stock': 0, 'error': 'internal: ' + str(e)[:200], 'shop_url_host': host}
