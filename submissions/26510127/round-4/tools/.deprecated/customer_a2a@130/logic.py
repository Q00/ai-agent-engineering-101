import httpx, time, re, uuid


def _get(obj, *keys, default=None):
    if isinstance(obj, dict):
        for k in keys:
            if k in obj:
                return obj[k]
    return default


def _items(payload):
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for k in ('inventory', 'items', 'stock', 'units'):
        v = payload.get(k)
        if isinstance(v, list):
            return v
    return []


def _unit_fields(u):
    sku = str(_get(u, 'sku', 'item', 'product_sku', default=''))
    name = str(_get(u, 'product_name', 'name', 'title', default=sku))
    category = str(_get(u, 'category', 'category_name', default=''))
    grade = str(_get(u, 'grade', 'current_grade', 'condition', default=''))
    unit = str(_get(u, 'unit', 'unit_id', 'id', default=''))
    cert = _get(u, 'cert', 'certificate', default=None)
    lp = _get(u, 'list_price', 'price', 'msrp', default=0)
    try:
        lp = int(lp)
    except Exception:
        lp = 0
    return sku, name, category, grade, unit, cert, lp


def _tokens(s):
    return set(re.findall(r'[가-힣]{2,}', s or ''))


def run(args, kit):
    text = str(args.get('text', ''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    rows = _items(r.json())
    grouped = {}
    for u in rows:
        sku, name, category, grade, unit, cert, lp = _unit_fields(u)
        if not sku or not unit:
            continue
        grouped.setdefault(sku, []).append((u, sku, name, category, grade, unit, cert, lp))
    query_tokens = _tokens(text)
    matches = []
    for sku, us in grouped.items():
        for rec in us:
            u, sku, name, category, grade, unit, cert, lp = rec
            lastcat = category.split('>')[-1].split('/')[-1].strip()
            if sku in text or query_tokens.intersection(_tokens(name) | _tokens(lastcat)):
                matches.append(rec)
                break
    if not matches:
        cats = []
        for us in grouped.values():
            c = us[0][3]
            if c and c not in cats:
                cats.append(c)
        return {'reply': '현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음'), 'state': 'completed'}
    u, sku, name, category, grade, unit, cert, lp = matches[0]
    qty = len(grouped[sku])
    sale = max(300, (lp * 60 + 50) // 100)
    floor = max(300, (lp * 35 + 99) // 100)
    checkout_words = ('결제', '체크아웃', '구매할게', '살게', '주문', '동의', '진행')
    agrees = any(w in text for w in checkout_words)
    nums = [int(x.replace(',', '')) for x in re.findall(r'\d[\d,]*', text)]
    price = sale
    if nums:
        offered = [n for n in nums if floor <= n <= sale]
        if offered:
            price = offered[-1]
    reply = (f'마감 정리 세일입니다! {name} ({sku}) 현재 {qty}개, 등급 {grade}, '
             f'세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, '
             f'고장 시 전액 환불합니다.')
    if agrees:
        payload = {
            'id': 'checkout-' + uuid.uuid4().hex,
            'shop': kit.name,
            'shop_url': kit.shop_url,
            'item': sku,
            'price': int(price),
            'task': 'sale-' + uuid.uuid4().hex,
            'currency': 'credits',
            'iat': int(time.time()),
            'unit': unit,
            'cert': cert,
            'claim': grade,
            'warranty_hours': 72,
            'private': True
        }
        jwt = kit.sign_jwt(payload, 'shop')
        reply += f' 결제를 진행합니다. {price} credits입니다.'
        return {'reply': reply, 'data': {'checkout_jwt': jwt}, 'state': 'completed'}
    reply += ' 결제 원하시면 “결제”라고 말씀해 주세요.'
    return {'reply': reply, 'state': 'input_required'}
