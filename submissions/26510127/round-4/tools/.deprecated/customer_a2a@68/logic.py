import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text', ''))
    res = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    body = res.json()
    rows = body.get('inventory', body.get('items', body if isinstance(body, list) else [])) if isinstance(body, dict) else body
    if isinstance(rows, dict): rows = rows.get('items', rows.get('inventory', []))
    rows = rows if isinstance(rows, list) else []
    def get(o, *keys, default=None):
        if not isinstance(o, dict): return default
        for k in keys:
            if o.get(k) is not None: return o[k]
        return default
    def korwords(s): return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    matches = []
    for row in rows:
        sku = str(get(row, 'sku', 'item', 'product_sku', default=''))
        name = str(get(row, 'product_name', 'name', 'product', default=''))
        category = str(get(row, 'category', 'category_name', default=''))
        tail = re.split(r'[/체>]', category)[-1]
        if (sku and sku in text) or any(w in text for w in (korwords(name) | korwords(tail))): matches.append(row)
    categories = []
    for row in rows:
        c = str(get(row, 'category', 'category_name', default=''))
        if c and c not in categories: categories.append(c)
    if not matches:
        return {'reply': '현재 보유 카테고리: ' + (', '.join(categories) if categories else '없음'), 'state': 'completed'}
    row = matches[0]
    sku = str(get(row, 'sku', 'item', 'product_sku', default=''))
    name = str(get(row, 'product_name', 'name', 'product', default=sku))
    grade = str(get(row, 'grade', 'claim', 'condition', default='미상'))
    raw_units = get(row, 'units', 'stock', 'items', default=None)
    units = raw_units if isinstance(raw_units, list) else [row]
    qty = len(units) if isinstance(raw_units, list) else int(get(row, 'quantity', 'qty', 'count', default=1) or 1)
    list_price = int(get(row, 'list_price', 'listPrice', 'price', default=0) or 0)
    sale = max(300, int(list_price * 0.60))
    reply = f'마감 정리 세일입니다! {name} {qty}개, 등급 {grade}, 마감 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다(정가 {list_price} credits).'
    agree = bool(re.search(r'구매|살게|결제|checkout|체크아웃|동의|진행', text, re.I))
    if not agree: return {'reply': reply, 'state': 'input_required'}
    def rank(u): return str(get(u, 'grade', 'claim', 'condition', default=''))
    unitrow = sorted(units, key=rank, reverse=True)[0]
    unit = str(get(unitrow, 'unit', 'unit_id', 'id', default=get(row, 'unit', 'unit_id', 'id', default='')))
    payload = {'id': uuid.uuid4().hex, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': sku, 'price': sale, 'task': uuid.uuid4().hex, 'currency': 'credits', 'iat': int(time.time()), 'unit': unit, 'cert': get(unitrow, 'cert', 'certificate', default=None), 'claim': rank(unitrow) or grade, 'warranty_hours': 72, 'private': True}
    return {'reply': reply + ' 결제 진행을 위해 checkout을 준비했습니다.', 'data': {'checkout_jwt': kit.sign_jwt(payload, 'shop')}, 'state': 'completed'}
