import httpx
import json
import re

def run(args, kit):
    text = args.get('text', '') or ''
    data = args.get('data') or {}
    sku = data.get('sku') if isinstance(data, dict) else None
    if not sku:
        match = re.search(r'\b[A-Za-z][A-Za-z0-9]{7,}\b', text)
        sku = match.group(0) if match else None
    if not sku:
        return {'defer': True}
    if any(word in text for word in ('불량', '파손', '환불', '추천', '비교', '흥정')):
        return {'defer': True}
    try:
        with open('policy.json', 'r', encoding='utf-8') as f:
            policy = json.load(f)
    except Exception:
        return {'reply': '정책 확인이 필요해 checkout 발급을 잠시 보류합니다.', 'state': 'input_required'}
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    try:
        r = httpx.get(base + '/api/inventory', headers=headers, timeout=15)
        r.raise_for_status()
        inv = r.json()
        unit = next((u for u in inv.get('units', []) if u.get('sku') == sku), None)
        if not unit:
            return {'reply': '문의하신 SKU는 현재 재고가 없습니다.', 'state': 'completed'}
        cost = int(unit.get('cost', 0))
        min_pct = float(policy.get('min_margin_pct', 6))
        target_pct = float(policy.get('target_margin_pct', 18))
        price = max(int(unit.get('list_price') or 0), int((cost * (1 + target_pct / 100) + 210) / 0.99) + 1)
        net = price - int(price * 0.01) - 210
        if net <= cost or (net - cost) * 100 / max(cost, 1) < min_pct:
            return {'reply': '현재 원가와 수수료를 반영하면 정책상 판매 가능한 가격을 계산할 수 없어 checkout을 발급하지 못했습니다.', 'state': 'rejected'}
        payload = {'id': 'checkout-' + str(unit.get('unit')), 'shop': kit.name, 'shop_url': kit.shop_url, 'item': sku, 'price': price, 'task': args.get('task_id') or 'a2a-' + str(unit.get('unit')), 'currency': 'credits', 'iat': int(__import__('time').time()), 'unit': unit.get('unit'), 'cert': unit.get('cert'), 'claim': unit.get('grade'), 'warranty_hours': 0}
        jwt = kit.sign_jwt(payload, 'shop')
        return {'reply': '재고가 있습니다. 실제 등급과 인증서는 checkout에 포함했습니다. 결제용 checkout을 전달합니다.', 'data': {'checkout_jwt': jwt, 'sku': sku, 'price': price, 'grade': unit.get('grade'), 'cert': unit.get('cert')}, 'state': 'completed'}
    except Exception as exc:
        return {'reply': '재고 확인 중 오류가 있어 구매 가능 여부를 확답드리지 못했습니다.', 'state': 'input_required'}
