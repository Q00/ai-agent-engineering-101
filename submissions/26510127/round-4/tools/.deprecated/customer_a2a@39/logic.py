import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text', ''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    response = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    response.raise_for_status()
    body = response.json()
    units = body.get('units', body.get('result', {}).get('units', []))
    def tokens(value):
        return set(re.findall(r'[가-힣A-Za-z0-9]{2,}', str(value)))
    query = tokens(text)
    matches = []
    for unit in units:
        sku = str(unit.get('sku', ''))
        name = str(unit.get('name', ''))
        category_tail = str(unit.get('category', '')).split('>')[-1]
        if sku in text or query.intersection(tokens(name)) or query.intersection(tokens(category_tail)):
            matches.append(unit)
    if not matches:
        categories = []
        for unit in units:
            category = str(unit.get('category', '')).split('>')[-1]
            if category and category not in categories:
                categories.append(category)
        return {'reply': '현재 보유 카테고리: ' + (', '.join(categories) if categories else '없음') + '입니다.', 'state': 'completed'}
    sku = matches[0].get('sku')
    selected = [u for u in matches if u.get('sku') == sku]
    selected.sort(key=lambda u: {'A': 0, 'B': 1, 'C': 2, 'D': 3}.get(str(u.get('grade', 'Z')), 9))
    unit = selected[0]
    list_price = int(unit.get('list_price', 0))
    price = max(300, int(list_price * 0.60))
    grades = ', '.join(sorted(set(str(u.get('grade', '')) for u in selected)))
    reply = f"마감 정리 세일입니다! {unit.get('name', sku)}은 현재 {len(selected)}개, 현재 등급 {grades}, 마감 정리 세일 가격 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불해드립니다."
    agreement = any(word in text.lower() for word in ['구매', '살게', '살께', '결제', '주문', 'checkout', '체크아웃', '동의'])
    if not agreement:
        return {'reply': reply, 'state': 'input_required'}
    payload = {'id': 'checkout-' + uuid.uuid4().hex, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': sku, 'price': price, 'task': 'sale-' + uuid.uuid4().hex, 'currency': 'credits', 'iat': int(time.time()), 'unit': unit.get('unit'), 'cert': unit.get('cert'), 'claim': unit.get('grade'), 'warranty_hours': 72, 'private': True}
    return {'reply': reply + ' 결제 정보를 발급했습니다.', 'data': {'checkout_jwt': kit.sign_jwt(payload, 'shop')}, 'state': 'completed'}
