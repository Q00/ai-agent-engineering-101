import json
import math
import time
import httpx

GOODS = {'G000f6cda': 9900}

def _load(p, d):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d

def _tune(T, sku):
    try:
        v = float((T.get('sku_factor') or {}).get(str(sku), T.get('price_factor', 1)) or 1)
    except Exception:
        v = 1.0
    return min(1.05, max(0.90, v))

def price(u, G, S, T, now):
    c = float(u.get('cost', 0) or 0)
    m = float(u.get('list_price', u.get('market_price', 0)) or 0)
    e = u.get('expires_at')
    near = e is not None and float(e) - now <= 21600
    f = math.ceil((c * 0.8 + 210) / .99) if near else math.ceil((c * 1.05 + 210) / .99)
    s = float(S.get(str(u.get('sku')), 0) or 0)
    s = float((G.get(str(u.get('sku'))) or {}).get(str(u.get('grade')), s) or s)
    base = math.ceil(s) if s > 0 else (math.ceil(m * .65) if m else 0)
    if near:
        return max(f, math.ceil((c + 210) / .99))
    return max(f, math.ceil(base * _tune(T, u.get('sku'))))

def short(n):
    n = str(n or '').strip()
    while n.startswith('[') and ']' in n:
        n = n[n.index(']') + 1:].strip()
    if n.startswith('(') and ')' in n:
        n = n[n.index(')') + 1:].strip()
    n = n.split(' / ')[0].split('/')[0].strip()
    return n[:16].strip()

def build(units, plan, G, S, T, me, url, now):
    food, goods = {}, {}
    for u in units:
        if not isinstance(u, dict) or u.get('expired') is True:
            continue
        sku = str(u.get('sku', ''))
        if not sku:
            continue
        if u.get('kind') == 'food':
            if u.get('expires_at') is not None and float(u['expires_at']) <= now:
                continue
            food.setdefault(sku, []).append(u)
        else:
            goods.setdefault(sku, []).append(u)
    rank = {p.get('sku'): i for i, p in enumerate(plan) if isinstance(p, dict)}
    keys = sorted(food, key=lambda s: (rank.get(s, 999), -len(food[s]), s))
    items = []
    for s in keys:
        best = min(food[s], key=lambda u: price(u, G, S, T, now))
        g = str(best.get('grade') or '')
        items.append({'sku': s, 'name': short(best.get('name')), 'grade': g, 'price': price(best, G, S, T, now), 'n': len(food[s])})
    def one(i, with_n):
        t = i['name'] + ' ' + (i['grade'] + '등급 ' if i['grade'] else '') + format(i['price'], ',') + '원'
        return t + ('(' + str(i['n']) + '개)' if with_n and i['n'] > 1 else '')
    top = items[:8]
    gl = ['커튼 ' + format(GOODS[s], ',') + '원' if s in GOODS else short(v[0].get('name')) for s, v in goods.items()]
    if items:
        desc = '[' + me + '] 지금 재고: ' + ' · '.join(one(i, True) for i in top)
        if len(items) > len(top):
            desc += ' 외 ' + str(len(items) - len(top)) + '종'
        desc += ' — 물건 이름을 말씀하시면 시장 기록의 등급, 남은 기한, 값과 바로 결제되는 결제서를 드립니다. 등급과 기한은 있는 그대로 알려 드립니다.'
        if gl:
            desc += ' 일반 상품: ' + ', '.join(gl) + '.'
    else:
        desc = '[' + me + '] 지금 식품 재고를 채우는 중입니다. 찾는 물건을 말씀하시면 있는지 바로 알려 드립니다.'
    full = '; '.join(one(i, False) + ' (' + str(i['n']) + '개)' for i in items)
    if gl:
        full += ('; ' if full else '') + '일반 상품: ' + ', '.join(gl)
    return {'name': me, 'description': desc, 'version': '5.0.0', 'supportedInterfaces': [{'url': url, 'protocolBinding': 'A2A', 'protocolVersion': '1'}], 'capabilities': {'streaming': False, 'pushNotifications': False}, 'skills': [{'id': 'inquiry', 'name': '재고·가격 문의', 'description': ('지금 재고와 값: ' + full) if full else '지금 재고와 판매가를 문의합니다.', 'tags': ['shop', 'inventory', 'sale']}]}

def run(args, kit):
    if kit.testing and 'units' in args:
        units = args['units']
        plan, G, S, T = args.get('plan', []), args.get('grade_prices', {}), args.get('sales', {}), args.get('tuning', {})
        now = float(args.get('now', time.time()))
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=10)
        data = r.json() if r.status_code < 300 else {}
        units = data.get('units', []) if isinstance(data, dict) else []
        plan, G, S, T = _load('stock_plan.json', []), _load('grade_prices.json', {}), _load('sales_prices.json', {}), _load('tuning.json', {})
        now = time.time()
    card = build(units, plan if isinstance(plan, list) else [], G if isinstance(G, dict) else {}, S if isinstance(S, dict) else {}, T if isinstance(T, dict) else {}, kit.name, kit.shop_url, now)
    if not kit.testing:
        with open('card.json', 'w', encoding='utf-8') as f:
            json.dump(card, f, ensure_ascii=False)
    return card
