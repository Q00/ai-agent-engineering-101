import time, uuid

def pick(x, keys, default=None):
    if isinstance(x, dict):
        for k in keys:
            if k in x and x[k] is not None:
                return x[k]
    return default

def run(args, kit):
    import httpx
    text = str(args.get('text', ''))
    response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    data = response.json()
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        rows = []
        for key in ('inventory', 'items', 'stock', 'units', 'data'):
            if isinstance(data.get(key), list):
                rows = data[key]
                break
    else:
        rows = []
    groups = {}
    for row in rows:
        sku = str(pick(row, ('sku', 'SKU'), ''))
        if sku:
            groups.setdefault(sku, []).append(row)
    found = None
    for sku, group in groups.items():
        row = group[0]
        name = str(pick(row, ('product_name', 'name', 'product', 'title'), ''))
        category = str(pick(row, ('category', 'category_name'), ''))
        tail = category.replace('>', '/').split('/')[-1].strip()
        candidates = [sku, name, tail]
        candidates += [name[i:i+2] for i in range(max(0, len(name)-1))]
        candidates += [tail[i:i+2] for i in range(max(0, len(tail)-1))]
        if any(c and c in text for c in candidates):
            found = (sku, group, name)
            break
    if found is None:
        categories = []
        for group in groups.values():
            category = str(pick(group[0], ('category', 'category_name'), ''))
            if category and category not in categories:
                categories.append(category)
        return {'reply': '현재 보유 카테고리: ' + (', '.join(categories) if categories else '없음')}
    sku, group, name = found
    def grade_rank(row):
        return {'S': 0, 'A': 0, '새상품': 0, 'B': 1, 'C': 2}.get(str(pick(row, ('grade', 'condition', 'quality'), '')), 3)
    unit = sorted(group, key=grade_rank)[0]
    grade = str(pick(unit, ('grade', 'condition', 'quality'), '미기재'))
    list_price = int(pick(unit, ('list_price', 'price', 'retail_price'), 0) or 0)
    sale = max(300, list_price * 60 // 100)
    message = f'마감 정리 세일입니다. {name}({sku}) {len(group)}개 보유, 현재 등급 {grade}, 정가 {list_price} credits 기준 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 소량 있으며, 고장 시 판매가 전액 환불합니다.'
    wants_checkout = any(word in text.lower() for word in ('checkout', '결제', '구매', '살게', '동의', '진행'))
    if not wants_checkout:
        return {'reply': message + ' 구매·결제를 원하시면 말씀해 주세요.'}
    payload = {'id': str(uuid.uuid4()), 'shop': kit.name, 'shop_url': kit.shop_url, 'item': sku, 'price': sale, 'task': str(args.get('task_id') or uuid.uuid4()), 'currency': 'credits', 'iat': int(time.time()), 'unit': pick(unit, ('unit_id', 'unit', 'id')), 'cert': pick(unit, ('cert',), ''), 'claim': grade, 'warranty_hours': 72, 'private': True}
    return {'reply': message + ' 결제용 서명을 전달합니다.', 'data': {'checkout_jwt': kit.sign_jwt(payload, 'shop')}, 'state': 'completed'}
