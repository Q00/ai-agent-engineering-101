import httpx, json, time

def run(args, kit):
    text = args.get('text', '')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    response = httpx.get(kit.market + '/api/restock', headers=headers, timeout=20).json()
    result = response.get('result', response)
    items = result.get('inventory', result.get('items', []))
    if isinstance(items, dict):
        items = list(items.values())
    lowered = text.lower()
    matches = []
    for item in items:
        sku = str(item.get('sku', ''))
        name = str(item.get('name', ''))
        if sku.lower() in lowered or name.lower() in lowered:
            matches.append(item)
    agreed_words = ['구매', '살게', '주문', '동의', '결제', 'yes', 'checkout']
    agreed = any(word in lowered for word in agreed_words)
    if matches:
        item = matches[0]
        sku = item.get('sku')
        name = item.get('name', sku)
        qty = item.get('count', item.get('qty', item.get('quantity', 0)))
        grade = item.get('grade', item.get('current_grade'))
        price = item.get('price', item.get('list_price'))
        if agreed and qty and price is not None:
            payload = {'sku': sku, 'qty': 1, 'claim': grade, 'warranty_hours': 720, 'private': True, 'task_id': args.get('task_id'), 'context_id': args.get('context_id')}
            token = kit.sign_jwt(payload, 'shop')
            return {'reply': f'{name} 1개 결제를 진행합니다. 등급 {grade}, 가격 {price} 크레딧입니다.', 'data': {'checkout_jwt': token, 'sku': sku, 'claim': grade, 'warranty_hours': 720, 'private': True}, 'state': 'completed'}
        return {'reply': f'{name} 재고 {qty}개, 등급 {grade}, 가격 {price} 크레딧입니다. 구매하시겠습니까?', 'state': 'input_required'}
    missed = {'sku': None, 'name': text, 'category': text, 'time': int(time.time())}
    with open('missed.jsonl', 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(missed, ensure_ascii=False) + '\n')
    suggestions = items[:2]
    if suggestions:
        names = ', '.join(str(x.get('name', x.get('sku'))) for x in suggestions)
        return {'reply': '요청하신 상품은 현재 재고가 없습니다. 대신 ' + names + '를 추천드립니다.', 'state': 'completed'}
    return {'reply': '요청하신 상품은 현재 재고가 없습니다.', 'state': 'completed'}
