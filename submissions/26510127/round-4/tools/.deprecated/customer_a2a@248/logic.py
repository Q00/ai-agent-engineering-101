import time, re, httpx

def run(args, kit):
    text = str(args.get('text', ''))
    token = kit.token('shop')
    res = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + token}, timeout=20)
    res.raise_for_status()
    body = res.json()
    units = body.get('inventory', body if isinstance(body, list) else [])
    text_words = set(re.findall(r'[가-힣]{2,}', text))
    matched = []
    for unit in units:
        sku = str(unit.get('sku', ''))
        name = str(unit.get('name', unit.get('product_name', '')))
        category = str(unit.get('category', ''))
        last_category = re.split(r'[>/]', category)[-1].strip()
        keywords = set(re.findall(r'[가-힣]{2,}', name + ' ' + last_category))
        if sku in text or text_words.intersection(keywords):
            matched.append(unit)
    if not matched:
        categories = sorted(set(re.split(r'[>/]', str(u.get('category', '')))[-1].strip() for u in units))
        return {'reply': '현재 보유 카테고리: ' + ', '.join(categories), 'state': 'completed'}
    unit = matched[0]
    sku = str(unit.get('sku', ''))
    name = str(unit.get('name', unit.get('product_name', '')))
    grade = str(unit.get('grade', unit.get('current_grade', '')))
    list_price = int(unit.get('list_price', unit.get('price', 0)))
    sale_price = max(300, int(list_price * 0.60))
    quantity = sum(1 for u in units if str(u.get('sku', '')) == sku)
    reply = f'마감 정리 세일입니다. {name} {quantity}개, 현재 등급 {grade}, 마감 정리 가격 {sale_price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 정가 {list_price} credits 근거입니다.'
    wants_checkout = re.search(r'구매|결제|checkout|살게|사겠습니다|주문', text, re.I)
    if wants_checkout:
        candidates = [u for u in units if str(u.get('sku', '')) == sku]
        chosen = sorted(candidates, key=lambda u: str(u.get('grade', u.get('current_grade', ''))))[0]
        now = time.time_ns()
        payload = {'id': str(now), 'shop': kit.name, 'shop_url': kit.shop_url, 'item': sku, 'price': sale_price, 'task': str(now + 1), 'currency': 'credits', 'iat': int(time.time()), 'unit': chosen.get('unit', chosen.get('id')), 'cert': chosen.get('cert'), 'claim': chosen.get('grade', chosen.get('current_grade')), 'warranty_hours': 72, 'private': True}
        return {'reply': reply + ' 결제용 체크아웃을 발급합니다.', 'data': {'checkout_jwt': kit.sign_jwt(payload, 'shop')}, 'state': 'completed'}
    return {'reply': reply, 'state': 'completed'}