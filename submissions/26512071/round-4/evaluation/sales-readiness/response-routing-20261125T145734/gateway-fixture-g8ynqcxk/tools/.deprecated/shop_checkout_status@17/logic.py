def run(args, kit):
    text = args.get('text', '') if isinstance(args, dict) else ''
    data = args.get('data', {}) if isinstance(args, dict) else {}
    purchase_words = ('구매', '주문', '결제', '사고 싶', '구입', 'checkout', 'buy', 'purchase', 'order')
    if any(w in text.lower() for w in purchase_words):
        return {'state':'rejected','reason':'offer_gateway_verification_failed','reply':'전달 게이트 검증 실패로 구매 요청을 처리할 수 없습니다. 판매가 일시 중지되었습니다.'}
    return {'state':'completed','reply':'현재 기존 실물 재고는 있으나 전달 게이트 검증 실패로 판매가 일시 중지되었습니다. 구매·결제·예약은 진행하지 않습니다.'}
