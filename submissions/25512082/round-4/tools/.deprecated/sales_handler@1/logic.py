import re

def run(args, kit):
    text = args.get('text','')
    # 결제서 발급은 명시적 합의와 정확한 상품/가격/수량이 모두 필요하지만,
    # 이 안전 핸들러는 자동 발급하지 않고 조건을 확인한다.
    has_sku = 'G0176d541' in text
    has_price = bool(re.search(r'8[,.]?900|8900', text))
    has_qty = bool(re.search(r'1개|수량\s*1|qty\s*[:=]?\s*1', text, re.I))
    intent = any(x in text for x in ['구매','사고 싶','주문','결제'])
    if has_sku and has_price and has_qty and intent:
        return {'reply':'상품·수량·가격을 확인했습니다. 최종 결제 의사를 “G0176d541 1개, 8,900 크레딧으로 구매 확정”이라고 다시 명시해 주세요. 확인 전에는 결제서를 발급하지 않습니다.','state':'input_required'}
    return {'defer':True}
