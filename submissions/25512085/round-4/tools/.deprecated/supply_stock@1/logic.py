import json
import httpx

def run(args, kit):
    try:
        with open('policy.json', 'r', encoding='utf-8') as f:
            policy = json.load(f)
    except Exception as exc:
        return {'ok': False, 'error': 'policy.json을 읽을 수 없어 입고를 중단했습니다', 'detail': str(exc)}
    if not policy.get('allow_restock', False):
        return {'ok': False, 'error': '정책에서 입고를 허용하지 않아 중단했습니다'}
    sku = args.get('sku')
    try:
        qty = int(args.get('qty', 0))
    except Exception:
        return {'ok': False, 'error': 'qty는 정수여야 합니다'}
    max_units = int(policy.get('max_units_per_sku', 20))
    if not sku or qty < 1 or qty > 20:
        return {'ok': False, 'error': 'sku와 1~20 사이 qty가 필요합니다'}
    if qty > max_units:
        return {'ok': False, 'error': '정책상 SKU당 최대 재고를 초과합니다', 'max_units_per_sku': max_units}
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    try:
        with httpx.Client(timeout=20) as c:
            invr = c.get(base + '/api/inventory', headers=headers)
            invr.raise_for_status()
            inv = invr.json()
            balance = int(inv.get('balance', 0))
            floor = int(policy.get('cash_floor_credits', 0))
            held = sum(1 for u in inv.get('units', []) if u.get('sku') == sku)
            if held + qty > max_units:
                return {'ok': False, 'error': '입고 후 SKU 재고가 정책 한도를 초과합니다', 'held': held, 'requested': qty, 'max_units_per_sku': max_units}
            wr = c.get(base + '/api/restock')
            wr.raise_for_status()
            window = wr.json()
            if not window.get('open'):
                return {'ok': False, 'error': '현재 입고창이 닫혀 있습니다', 'window': window}
            quote_resp = c.post(base + '/api/supply', headers=headers, json={'sku': sku, 'qty': qty})
            if quote_resp.status_code != 402:
                return {'ok': False, 'error': '도매 견적 단계에서 402를 받지 못했습니다', 'status': quote_resp.status_code, 'body': quote_resp.text[:2000]}
            quote_body = quote_resp.json()
            quote = quote_body.get('quote', quote_body)
            total = int(quote.get('total', quote_body.get('total', 0)))
            if balance - total < floor:
                return {'ok': False, 'error': '입고 후 잔고가 cash_floor_credits 아래로 내려가므로 송금하지 않았습니다', 'balance': balance, 'quote_total': total, 'cash_floor_credits': floor, 'quote': quote}
            pay = quote_body.get('pay', quote.get('pay'))
            if not pay or not all(k in pay for k in ('to', 'wei', 'data')):
                return {'ok': False, 'error': '견적 응답에 필요한 송금 정보가 없습니다', 'quote': quote_body}
            tx_hash = kit.pay(pay['to'], str(pay['wei']), pay['data'], role='shop')
            confirm = c.post(base + '/api/supply', headers=headers, json={'quote': quote, 'tx_hash': tx_hash})
            confirm.raise_for_status()
            return {'ok': True, 'balance_before': balance, 'cash_floor_credits': floor, 'quote': quote, 'tx_hash': tx_hash, 'result': confirm.json()}
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}
