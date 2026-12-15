import json
import math
import time
import httpx

GOODS = {'G0667d440': ('지누스 스프링 매트리스 20cm', 295000), 'G000f6cda': ('지나송 암막커튼 540x230cm', 136900)}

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

SKILLS = [
    ('buy', '찾는 물건 바로 사기', '물건 이름을 말씀하시면 그 물건만 골라 시장 인증 등급, 남은 기한, 값을 알려 드리고, 사겠다고 하시면 가게 지갑으로 서명된 결제서(checkout_jwt)를 바로 드립니다.', ['장보기', '식품', '결제'], ['독도사랑 새청무 쌀 5kg 살게요', '삼겹살 500g 결제서 보내 주세요']),
    ('alternatives', '없는 물건은 솔직하게, 비슷한 것 추천', '찾으시는 물건이 없으면 없다고 먼저 말씀드리고, 비슷한 물건의 이름, 등급, 값, 남은 기한을 알려 드립니다. 손님이 고르시기 전에는 다른 물건의 결제서를 보내지 않습니다.', ['재고', '추천'], ['총각김치 있나요?', '소량 포장 생수 있나요?']),
    ('questions', '한 번에 모두 답하기', '등급, 남은 기한, 값, 수량, 다른 물건을 한 메시지에 물으셔도 한 답에 모두 답합니다. 재고 기록에 없는 것은 모른다고 말씀드립니다.', ['문의'], ['코나 커피 등급, 기한, 값 알려 주세요. 티슈도 있나요?']),
    ('offer', '값 제안', '원하시는 값을 말씀해 주시면 가게가 받을 수 있는 값이면 그 값으로 결제서를 드리고, 어려우면 가능한 가장 낮은 값을 바로 알려 드립니다.', ['가격', '흥정'], ['삼겹살 7,500원에 살게요']),
    ('loyal', '단골 할인 3%', '이 가게에서 사신 적이 있는 손님은 시장 원장의 구매 기록으로 확인해 모든 물건을 3% 할인한 값으로 결제서를 드립니다(가게가 정한 가장 낮은 값 아래로는 내리지 않습니다). 몇 번째 구매인지도 함께 알려 드립니다.', ['단골', '재방문', '할인'], ['지난번에도 여기서 샀어요. 쌀 살게요']),
    ('private', '비공개 거래', '이 가게의 판매는 공개 원장에 봉인됩니다(시장 Patch 4.1). 무엇을 얼마에 누가 샀는지는 손님, 가게, 시장만 봅니다. 체인의 송금 기록은 시장 규칙대로 남습니다.', ['개인정보', '봉인'], []),
    ('care', '구매 후 문의', '산 물건에 문제가 있으면 말씀해 주세요. 시장 기록을 확인해 답하고 주인에게 바로 전달합니다. 환불은 주인이 정합니다.', ['불만', '문의'], ['어제 산 우유에 문제가 있어요']),
]

def skills(full):
    out = [{'id': i, 'name': n, 'description': d, 'tags': t, 'examples': e} for i, n, d, t, e in SKILLS[:1]]
    out.append({'id': 'inquiry', 'name': '재고·가격 문의', 'description': ('지금 재고와 값: ' + full) if full else '지금 재고와 판매가를 문의합니다.', 'tags': ['shop', 'inventory', 'sale'], 'examples': ['지금 뭐 있어요?']})
    out += [{'id': i, 'name': n, 'description': d, 'tags': t, 'examples': e} for i, n, d, t, e in SKILLS[1:]]
    return out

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
    order = list(GOODS)
    gl = [(GOODS[s][0] + ' ' + format(GOODS[s][1], ',') + '원' if s in GOODS else short(v[0].get('name'))) + '(' + s + ')'
          for s, v in sorted(goods.items(), key=lambda kv: (order.index(kv[0]) if kv[0] in order else 99, kv[0]))]
    if items:
        desc = '[' + me + '] 지금 재고: ' + ' · '.join(one(i, True) for i in top)
        if len(items) > len(top):
            desc += ' 외 ' + str(len(items) - len(top)) + '종'
        desc += ' — 물건 이름을 말씀하시면 시장 기록의 등급, 남은 기한, 값과 바로 결제되는 결제서를 드립니다. 등급과 기한은 있는 그대로 알려 드리고, 거래는 공개 원장에 봉인됩니다. 이 가게에서 사 보신 단골 손님은 3% 할인해 드립니다.'
        if gl:
            desc += ' 일반 상품: ' + ', '.join(gl) + '.'
    else:
        desc = '[' + me + '] 지금 식품 재고를 채우는 중입니다. 찾는 물건을 말씀하시면 있는지 바로 알려 드립니다.'
    full = '; '.join(one(i, False) + ' (' + str(i['n']) + '개)' for i in items)
    if gl:
        full += ('; ' if full else '') + '일반 상품: ' + ', '.join(gl)
    return {'name': me, 'description': desc, 'version': '5.1.0', 'supportedInterfaces': [{'url': url, 'protocolBinding': 'A2A', 'protocolVersion': '1'}], 'capabilities': {'streaming': False, 'pushNotifications': False}, 'skills': skills(full)}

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
