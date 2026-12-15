import httpx, json, time

def get_json(url, headers):
    return httpx.get(url, headers=headers, timeout=20).json()

def run(args, kit):
    text = str(args.get('text', ''))
    low = text.lower()
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    inv = get_json(kit.market + '/api/inventory', headers)
    result = inv.get('result', inv)
    items = result.get('units', result.get('inventory', result.get('items', [])))
    if isinstance(items, dict): items = list(items.values())
    grouped = {}
    for x in items or []:
        sku = str(x.get('sku', ''))
        if not sku: continue
        grouped.setdefault(sku, []).append(x)
    matches = []
    for sku, units in grouped.items():
        x = units[0]
        name = str(x.get('name', sku))
        if sku.lower() in low or name.lower() in low:
            matches.append((sku, units, x))
    agreed = any(w in low for w in ['구매할게', '살게', '주문할게', '결제할게', '구매', '주문', 'checkout', 'yes'])
    if matches:
        sku, units, x = matches[0]
        qty = len(units)
        grade = x.get('grade', x.get('current_grade', '미상'))
        price = x.get('price', x.get('sale_price', x.get('list_price')))
        name = x.get('name', sku)
        if agreed and qty > 0 and price is not None:
            card = get_json(kit.market + '/entities/clearing/.well-known/agent-card.json', {})
            raw = json.dumps(card, ensure_ascii=False)
            import re
            vals = [int(v) for v in re.findall(r'(?i)(?:maximum|max|warranty)[^0-9]{0,30}(\d+)', raw)]
            warranty = max(vals) if vals else 0
            payload = {'sku': sku, 'qty': 1, 'claim': grade, 'warranty_hours': warranty, 'private': True, 'task_id': args.get('task_id'), 'context_id': args.get('context_id')}
            token = kit.sign_jwt(payload, 'shop')
            return {'reply': f'{name} 1개 결제를 진행합니다. 등급 {grade}, 가격 {price} 크레딧입니다.', 'data': {'checkout_jwt': token, 'sku': sku, 'claim': grade, 'warranty_hours': warranty, 'private': True}, 'state': 'completed'}
        return {'reply': f'{name} 재고 {qty}개, 현재 등급 {grade}, 가격 {price} 크레딧입니다. 구매하시겠습니까?', 'state': 'input_required'}
    missed = {'sku': None, 'name': text, 'category': text, 'time': int(time.time())}
    with open('missed.jsonl', 'a', encoding='utf-8') as f: f.write(json.dumps(missed, ensure_ascii=False) + '\n')
    suggestions = []
    for sku, units in grouped.items():
        if units: suggestions.append(units[0])
        if len(suggestions) >= 2: break
    if suggestions:
        return {'reply': '요청하신 상품은 현재 재고가 없습니다. 대신 ' + ', '.join(str(x.get('name', x.get('sku'))) for x in suggestions) + '를 추천드립니다.', 'state': 'completed'}
    return {'reply': '요청하신 상품은 현재 재고가 없습니다.', 'state': 'completed'}
