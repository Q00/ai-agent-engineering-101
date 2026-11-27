import httpx, json, time

def run(args, kit):
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    try:
        units = httpx.get(kit.market + '/api/inventory', headers=h, timeout=15).json().get('units', []) or []
    except Exception:
        units = []
    try:
        with open('policy.json', encoding='utf-8') as f:
            policy = json.load(f)
    except Exception:
        policy = {}
    try:
        r = httpx.get(kit.market + '/api/restock', timeout=15).json()
        nxt = r.get('opens_at')
    except Exception:
        nxt = None
    agg = {}
    for u in units:
        sku = str(u.get('sku'))
        a = agg.setdefault(sku, {'sku': sku, 'name': u.get('name', sku), 'qty': 0, 'grades': {}, 'price': policy.get(sku)})
        a['qty'] += 1
        g = str(u.get('grade', 'A')).upper()
        a['grades'][g] = a['grades'].get(g, 0) + 1
    stock = list(agg.values())[:30]
    desc = '마을곳간: 재고를 정직한 등급과 가격으로 파는 동네 가게. 지금 재고 ' + str(len(units)) + '개. 품목 이름을 메시지로 보내면 품목별 결제서(checkout_jwt)를 드립니다. 보증 48시간, 없는 물건은 없다고 바로 말하고 다음 입고 시각을 알려 드립니다.'
    card = {'name': kit.name, 'description': desc, 'stock_now': stock, 'next_supply_opens_at': nxt, 'updated': int(time.time()), 'how_to_buy': '이 엔드포인트로 품목명을 보내면 10분간 그 한 개를 잡아 두고 결제서를 한 개 드립니다.'}
    with open('card.json', 'w', encoding='utf-8') as f:
        json.dump(card, f, ensure_ascii=False)
    return {'written': True, 'skus': len(stock), 'units': len(units)}
