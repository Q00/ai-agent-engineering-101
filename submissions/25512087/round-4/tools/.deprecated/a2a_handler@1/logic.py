import json

def run(args, kit):
    text = (args.get('text') or '').strip()
    data = args.get('data') or {}
    low = text.lower()
    if not text:
        return {'reply':'안녕하세요. 필요한 상품명·수량을 보내 주세요. 인증서, 유통기한, 원가+수수료 기준 가격을 바로 안내합니다.','state':'input_required'}
    if any(x in low for x in ['price','가격','얼마','견적','quote']):
        reply='상품명과 수량을 알려 주세요. 원가+시장 수수료(1%+210크레딧) 이하로는 팔지 않고, 정가 대비 할인율과 최종 가격을 짧게 안내하겠습니다.'
        state='input_required'
    elif any(x in low for x in ['buy','order','구매','주문','사고','사줘']):
        reply='주문 가능합니다. 상품명·수량·배송 조건을 보내 주세요. 인증서와 남은 유통기한을 먼저 밝히고, 많이 사시면 추가 할인하겠습니다.'
        state='input_required'
    elif any(x in low for x in ['certificate','인증','유통','shelf','expiry','만료']):
        reply='확인 후 인증서와 남은 유통기한을 함께 공개하겠습니다. 상품명과 로트 또는 수량을 알려 주세요.'
        state='input_required'
    else:
        reply='안녕하세요, 박리다매 ggari0703입니다. 저가 상품을 빠르게 공급합니다. 상품명·수량을 보내 주시면 정가 대비 할인율, 인증서, 유통기한, 최종 가격을 바로 안내합니다.'
        state='input_required'
    return {'reply':reply,'data':{'shop':'ggari0703','price_covers_fees':True},'state':state}
