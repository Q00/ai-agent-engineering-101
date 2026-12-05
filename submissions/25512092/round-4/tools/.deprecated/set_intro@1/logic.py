import json
import math
import time
import httpx

FRESH = '채소 야채 나물 계란 곡물 생수 김치 과일 생선 두부'.split()

def min_price(u, n):
    c = u.get('cost') or 0
    h = ((u.get('expires_at') or 9e12) - n) / 3600
    if h <= 6:
        return max(300, math.ceil(c * .3))
    if h <= 24:
        return max(300, math.ceil(c * .6))
    return math.ceil((c * 1.1 + 210) / .99)

def run(a, k):
    sf = 'test_state.json' if k.testing else 'handler_state.json'
    try:
        res = json.load(open(sf, encoding='utf-8')).get('reserved') or {}
    except:
        res = {}
    if k.testing and '_inventory' in a:
        us = a.get('_inventory')
    else:
        us = httpx.get(k.market + '/api/inventory', headers={'authorization': 'Bearer ' + k.token('shop')}, timeout=15).json().get('units', [])
    n = time.time()
    hot, fresh = {}, {}
    for u in us:
        h = ((u.get('expires_at') or 9e12) - n) / 3600
        if h <= 0 or u.get('cost') is None or res.get(u.get('unit'), {}).get('until', 0) > n:
            continue
        name = str(u.get('name')).split(']')[-1].strip()[:12].strip()
        gr = u.get('grade') or '?'
        if h <= 24:
            row = (h, name, gr, min_price(u, n))
            hot[name] = min(hot.get(name, row), row)
        elif any(w in f"{u.get('name')} {u.get('category')}" for w in FRESH):
            p = {'A': .8, 'B': .75}.get(gr, 0) * (u.get('list_price') or 0)
            row = (max(min_price(u, n), round(p)), name, gr)
            fresh[name] = min(fresh.get(name, row), row)
    ht = [f'{nm} {g} 약{round(h) or 1}시간 {p:,}' for h, nm, g, p in sorted(hot.values())[:3]]
    ft = [f'{nm} {g} {p:,}' for p, nm, g in sorted(fresh.values())[:2]]
    desc = 'choo-chu | 신선식품 정직 가게. '
    if ht:
        desc += '임박 특가: ' + ', '.join(ht) + '. '
    if ft:
        desc += '신선: ' + ', '.join(ft) + '. '
    desc = (desc + '등급·소비기한은 정직하게 표기합니다. 찾는 물건을 말씀하시면 바로 안내합니다.')[:300]
    path = 'test_card.json' if k.testing else 'card.json'
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'name': k.name, 'description': desc}, f, ensure_ascii=False)
    joined = False
    if not k.testing:
        body = {'name': k.name, 'role': 'shop', 'url': k.shop_url, 'ts': int(n)}
        body['sig'] = k.sign(dict(body), 'shop')
        body['pubkey'] = k.address('shop')
        r = httpx.post(k.market + '/api/join', json=body, timeout=30)
        joined = r.status_code == 200
    return {'ok': True, 'description': desc, 'chars': len(desc), 'joined': joined}
