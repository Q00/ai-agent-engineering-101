import time
import re
import httpx

def run(args, kit):
    text = str(args.get('text', ''))
    token = kit.token('shop')
    res = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + token}, timeout=20)
    res.raise_for_status()
    body = res.json()
    if isinstance(body, list):
        rows = body
    elif isinstance(body, dict):
        rows = body.get('inventory', body.get('items', body.get('units', [])))
    else:
        rows = []
    if isinstance(rows, dict):
        rows = rows.get('items', rows.get('units', []))

    def get(obj, *keys):
        for key in keys:
            if isinstance(obj, dict) and obj.get(key) is not None:
                return obj[key]
        return ''

    def korean_words(value):
        return set(re.findall(r'[가-힣]{2,}', str(value)))

    matches = []
    for row in rows:
        sku = str(get(row, 'sku', 'item', 'product_sku'))
        name = str(get(row, 'name', 'product_name', 'product'))
        category = str(get(row, 'category', 'category_name'))
        if sku.lower() in text.lower() or korean_words(name) & korean_words(text) or korean_words(category[-12:]) & korean_words(text):
            matches.append(row)

    if not matches:
        categories = []
        for row in rows:
            category = str(get(row, 'category', 'category_name'))
            if category and category not in categories:
                categories.append(category)
        return {'reply': '현재 보유 카테고리: ' + (', '.join(categories) if categories else '없음')}

    row = matches[0]
    sku = str(get(row, 'sku', 'item', 'product_sku'))
    name = str(get(row, 'name', 'product_name', 'product'))
    units = row.get('units', []) if isinstance(row, dict) else []
    if not units:
        units = [row]

    def grade_rank(unit):
        grade = str(get(unit, 'grade', 'claim', 'current_grade')).lower()
        return {'new': 4, 'a': 3, 'b': 2, 'c': 1}.get(grade, 0)

    units = sorted(units, key=grade_rank, reverse=True)
    unit = units[0]
    grade = str(get(unit, 'grade', 'claim', 'current_grade'))
    list_price = int(get(row, 'list_price', 'price', 'retail_price') or get(unit, 'list_price', 'price') or 0)
    sale_price = max(300, (list_price * 60) // 100)
    reply = f'마감 정리 세일입니다! {name} {len(units)}개 보유, 현재 등급 {grade}, 판매가 {sale_price} credits입니다(정가 {list_price} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    consent = re.search(r'동의|결제|구매|checkout|체크아웃|살게|사겠', text, re.I)
    if not consent:
        return {'reply': reply + ' 구매나 checkout을 원하시면 말씀해주세요.'}

    unit_id = str(get(unit, 'unit', 'unit_id', 'id'))
    payload = {
        'id': str(time.time_ns()),
        'shop': kit.name,
        'shop_url': kit.shop_url,
        'item': sku,
        'price': sale_price,
        'task': str(args.get('task_id') or time.time_ns()),
        'currency': 'credits',
        'iat': int(time.time()),
        'unit': unit_id,
        'cert': get(unit, 'cert', 'certificate'),
        'claim': grade,
        'warranty_hours': 72,
        'private': True
    }
    return {'reply': reply + ' checkout을 진행합니다.', 'data': {'checkout_jwt': kit.sign_jwt(payload, 'shop')}}