import json

def run(args, kit):
    if kit.testing and 'test_prices' in args:
        prices = args['test_prices']
    else:
        try:
            with open('prices.json', encoding='utf-8') as f:
                prices = json.load(f)
        except Exception as e:
            return {'error': '가격표를 읽지 못해 카드를 변경하지 않았습니다', 'detail': str(e)}
    if not isinstance(prices, list):
        return {'error': '가격표 형식 오류'}
    clean = []
    for x in prices:
        if not all(k in x for k in ('sku', '품목', '등급', '가격', '원가')):
            return {'error': '가격표 항목 누락'}
        price = int(x['가격'])
        if price * 0.99 <= 420:
            return {'error': '고정비(420) 미달 가격 포함', 'sku': x['sku'], 'price': price}
        p = {'sku': str(x['sku']), 'item': str(x['품목']), 'grade': str(x['등급']), 'price': price}
        if p not in clean:
            clean.append(p)
    try:
        with open('card.json', encoding='utf-8') as f:
            card = json.load(f)
    except FileNotFoundError:
        card = {}
    lines = ', '.join(f"{x['item']}({x['sku']}) {x['grade']}급 {x['price']} credits" for x in clean)
    card.update({
        'name': kit.name,
        'description': args.get('description', '주문 가능한 재고만 판매합니다.') + ' 판매 품목·등급·가격: ' + (lines or '현재 등록 없음'),
        'version': '1.1',
        'provider': {'organization': kit.name},
        'supportedInterfaces': [{'url': kit.shop_url, 'protocolBinding': 'A2A/ACP', 'protocolVersion': '1'}],
        'capabilities': {'streaming': False, 'pushNotifications': False},
        'products': clean,
        'policies': {
            'grades': '시장 인증서에 기재된 등급만 표시하며 임의로 상향하지 않습니다.',
            'warranty': 'checkout에 기재된 보증 시간과 범위를 따릅니다.',
            'refund': '주문과 원 송금인을 확인한 경우에 한해 1회 환불합니다.',
            'availability': '재고가 확인된 SKU만 판매하며 품절 상품은 약속하지 않습니다.'
        }
    })
    with open('card.json', 'w', encoding='utf-8') as f:
        json.dump(card, f, ensure_ascii=False, indent=2)
    with open('card.json', encoding='utf-8') as f:
        saved = json.load(f)
    return {'ok': saved.get('products') == clean, 'count': len(clean), 'products': saved.get('products')}
