import httpx

def run(args, kit):
    skus = args.get('skus')
    qty = args.get('qty')
    live = args.get('live', False) is True
    if not isinstance(skus, list) or len(skus) != 1 or not isinstance(skus[0], str) or not skus[0].strip():
        return {'ok': False, 'error': 'skus는 SKU 하나의 배열이어야 합니다.'}
    if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1 or qty > 20:
        return {'ok': False, 'error': 'qty는 1~20 정수여야 합니다.'}
    url = kit.market.rstrip('/') + '/api/supply'
    headers = {'authorization': 'Bearer ' + kit.token('shop'), 'content-type': 'application/json'}
    try:
        r = httpx.post(url, headers=headers, json={'sku': skus[0], 'qty': qty}, timeout=30)
        body = r.json()
    except Exception as e:
        return {'ok': False, 'error': '도매시장 연결 또는 응답 오류', 'detail': str(e)}
    if r.status_code not in (200, 402):
        return {'ok': False, 'status': r.status_code, 'response': body}
    if not live:
        return {'ok': True, 'mode': 'quote', 'status': r.status_code, 'quote': body}
    auth = args.get('owner_authorization')
    expected = args.get('expected_sale_price')
    if not isinstance(auth, dict):
        return {'ok': False, 'error': 'live 구매에는 owner_authorization이 필요합니다.', 'quote': body}
    if auth.get('sku') is not None and auth.get('sku') != skus[0]:
        return {'ok': False, 'error': '승인 SKU 불일치', 'quote': body}
    if auth.get('qty') is not None and auth.get('qty') != qty:
        return {'ok': False, 'error': '승인 수량 불일치', 'quote': body}
    if not isinstance(expected, (int, float)) or isinstance(expected, bool) or expected <= 0:
        return {'ok': False, 'error': 'expected_sale_price가 필요합니다.', 'quote': body}
    total = body.get('total')
    pay = body.get('pay')
    quote_id = body.get('quote')
    if not isinstance(total, (int, float)) or isinstance(total, bool) or total <= 0 or not isinstance(pay, dict):
        return {'ok': False, 'error': '유효한 결제 견적이 아닙니다.', 'quote': body}
    if not isinstance(quote_id, str) or not quote_id:
        return {'ok': False, 'error': '견적 식별자가 없습니다.', 'quote': body}
    if not isinstance(pay.get('to'), str) or not pay['to'] or not isinstance(pay.get('data'), str) or not pay['data'].startswith('0x') or not isinstance(pay.get('wei'), (int, str)):
        return {'ok': False, 'error': '결제 필드가 불완전합니다.', 'quote': body}
    if isinstance(pay.get('wei'), int) and pay['wei'] <= 0:
        return {'ok': False, 'error': '결제 금액이 유효하지 않습니다.', 'quote': body}
    if isinstance(auth.get('max_total'), (int, float)) and not isinstance(auth.get('max_total'), bool) and total > auth['max_total']:
        return {'ok': False, 'error': '승인 최대 총액 초과', 'quote': body}
    if expected < total * 1.10:
        return {'ok': False, 'error': '10% ROI 기준 미달', 'quote': body}
    approved = auth.get('expected_sale_price')
    if isinstance(approved, (int, float)) and not isinstance(approved, bool) and expected > approved:
        return {'ok': False, 'error': '승인 예상 판매가 초과', 'quote': body}
    try:
        tx = kit.pay(pay['to'], int(pay['wei']), pay['data'], role='shop')
    except Exception as e:
        return {'ok': False, 'error': '결제 실패', 'detail': str(e), 'quote': body}
    if not isinstance(tx, str) or not tx.startswith('0x'):
        return {'ok': False, 'error': '결제 실패', 'tx_hash': tx, 'quote': body}
    try:
        r2 = httpx.post(url, headers=headers, json={'quote': quote_id, 'tx_hash': tx}, timeout=30)
        out = r2.json()
    except Exception as e:
        return {'ok': False, 'error': '구매 확정 오류', 'tx_hash': tx, 'detail': str(e)}
    return {'ok': r2.status_code == 200, 'status': r2.status_code, 'tx_hash': tx, 'purchase': out}
