import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text', ''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    r.raise_for_status()
    raw = r.json()
    items = raw.get('items', raw.get('inventory', [])) if isinstance(raw, dict) else raw
    if isinstance(items, dict): items = items.get('items', items.get('inventory', []))
    def v(x, *ks):
        for k in ks:
            if isinstance(x, dict) and x.get(k) is not None: return x[k]
        return None
    def units(x):
        us = v(x, 'units', 'stock', 'inventory')
        if isinstance(us, list): return [u for u in us if isinstance(u, dict) and str(v(u, 'status') or 'in_stock').lower() in ('in_stock','available','stock')]
        return [x] if isinstance(x, dict) and str(v(x, 'status') or 'in_stock').lower() in ('in_stock','available','stock') else []
    def sale(x): return max(300, int(v(x, 'list_price','listPrice','price','list') or 0) * 60 // 100)
    def keys(x):
        name = str(v(x, 'product_name','productName','name') or '')
        cat = str(v(x, 'category') or '').split('/')[-1]
        return set(re.findall(r'[가-힣]{2,}', name + ' ' + cat)) | {str(v(x, 'sku','SKU') or '')}
    matches = [(x, units(x)) for x in items if isinstance(x, dict) and any(k and k in text for k in keys(x))]
    matches = [(x, us) for x, us in matches if us]
    if not matches:
        cats = []
        for x in items:
            c = str(v(x, 'category') or '')
            if c and c not in cats: cats.append(c)
        return {'reply': '현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음') + '입니다.', 'state': 'completed'}
    lines = []
    for x, us in matches:
        lines.append(f"{v(x,'product_name','productName','name') or v(x,'sku','SKU')} {len(us)}개, 현재 등급 {v(x,'grade','current_grade','currentGrade') or '미기재'}, 마감 정리 세일가 {sale(x)} credits입니다.")
    reply = '마감 정리 세일입니다. ' + ' '.join(lines) + ' 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if re.search(r'checkout|결제|구매|살게|사겠습니다|동의|주문', text, re.I) and len(matches) == 1:
        x, us = matches[0]
        u = sorted(us, key=lambda z: str(v(z,'grade','current_grade','currentGrade') or ''))[0]
        cert = v(u, 'cert')
        payload = {'id': uuid.uuid4().hex, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': str(v(x,'sku','SKU')), 'price': sale(x), 'task': uuid.uuid4().hex, 'currency': 'credits', 'iat': int(time.time()), 'unit': v(u,'unit','unit_id','unitId','id'), 'claim': v(u,'grade','current_grade','currentGrade') or v(x,'grade','current_grade','currentGrade'), 'warranty_hours': 72, 'private': True}
        if cert is not None: payload['cert'] = cert
        return {'reply': reply + ' checkout 준비했습니다.', 'data': {'checkout_jwt': kit.sign_jwt(payload, 'shop')}, 'state': 'completed'}
    return {'reply': reply, 'state': 'input_required'}
