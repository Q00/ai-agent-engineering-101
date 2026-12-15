import httpx, time, re

def run(args, kit):
    text = str(args.get('text', ''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    response = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    inv = response.json()
    units = inv.get('inventory', inv if isinstance(inv, list) else [])
    available = []
    for unit in units:
        status = unit.get('status')
        if unit.get('in_stock', status in ('in_stock', 'available', None)):
            available.append(unit)
    matched = []
    for unit in available:
        sku = str(unit.get('sku', ''))
        name = str(unit.get('product_name', unit.get('name', '')))
        category = str(unit.get('category', '')).split('/')[-1]
        words = re.findall(r'[가-힣]{2,}', name + ' ' + category)
        if sku in text or any(word in text for word in words):
            matched.append(unit)
    if not matched:
        categories = []
        for unit in available:
            category = str(unit.get('category', '')).split('/')[-1]
            if category not in categories:
                categories.append(category)
        return {'reply': '현재 판매 중인 카테고리: ' + ', '.join(categories), 'state': 'completed'}
    def sale_price(unit):
        listed = int(unit.get('list_price', unit.get('price', 0)))
        return max(300, (listed * 60) // 100)
    selected = sorted(matched, key=lambda unit: {'A': 3, 'B': 2, 'C': 1}.get(str(unit.get('grade', '')), 0), reverse=True)[0]
    name = selected.get('product_name', selected.get('name', selected.get('sku', '상품')))
    grade = selected.get('grade', '미상')
    price = sale_price(selected)
    reply = f'마감 정리 세일입니다. {name} {len(matched)}개, 현재 등급 {grade}, 마감가 {price} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agreement = any(word in text.lower() for word in ['구매', '결제', 'checkout', '체크아웃', '살게', '사겠습니다', '동의'])
    if agreement:
        now = time.time_ns()
        payload = {
            'id': f'{kit.name}-{now}',
            'shop': kit.name,
            'shop_url': kit.shop_url,
            'item': str(selected.get('sku', '')),
            'price': price,
            'task': args.get('task_id') or f'task-{now}',
            'currency': 'credits',
            'iat': int(time.time()),
            'unit': selected.get('unit_id', selected.get('id')),
            'cert': selected.get('cert', ''),
            'claim': grade,
            'warranty_hours': 72,
            'private': True
        }
        return {'reply': reply + ' 결제 진행용 checkout_jwt를 발급합니다.', 'data': {'checkout_jwt': kit.sign_jwt(payload, 'shop')}, 'state': 'completed'}
    return {'reply': reply, 'state': 'completed'}
