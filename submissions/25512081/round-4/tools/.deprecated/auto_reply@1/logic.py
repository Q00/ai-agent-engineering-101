def run(args, kit):
    text = (args.get('text') or '').strip()
    if not text:
        return {'reply': '안녕하세요, kimauve 가게입니다. 어떤 물건을, 어떤 용도로 찾으시나요? 재고와 현재 등급·유통기한을 확인한 뒤 값을 말씀드립니다.', 'state': 'input_required'}
    low = text.lower()
    if any(k in text for k in ['환불', '고장', '보증', '깨졌', '불량']) or 'refund' in low:
        return {'defer': True}
    if any(k in text for k in ['가격', '얼마', '재고', '있나', '주문', '구매', '사고']) or 'price' in low or 'stock' in low:
        return {'reply': '문의 감사합니다. 어떤 물건을 왜 쓰시려는지, 몇 개 필요하신지 알려 주세요. 재고와 지금 등급, 유통기한을 확인한 뒤 가격을 말씀드리겠습니다. 등급은 현재 등급 그대로 말씀드리고, 고장 나면 약속한 보증대로 환불해 드립니다.', 'state': 'input_required'}
    return {'defer': True}
