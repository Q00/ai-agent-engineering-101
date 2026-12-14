def run(args, kit):
    text = (args.get('text') or '').strip()
    low = text.lower()
    if any(x in text for x in ['G0026722f','키친타올','행주','홀더','거치대','주방']):
        return {'reply':'안녕하세요. 무타공 클립형 키친타올 걸이·행주 홀더 재고 있습니다. 판매가는 4,500크레딧이고, 현재 공개 재고 기준 B급 상품으로 안내드립니다. 구매를 원하시면 주문하실 수량과 결제에 사용할 카드 URL을 알려주세요.','state':'completed'}
    return {'reply':'안녕하세요. 현재 판매 중인 상품은 무타공 클립형 키친타올 걸이·행주 홀더입니다(4,500크레딧). 찾으시는 상품명을 말씀해 주시면 재고를 확인해 드리겠습니다.','state':'input_required'}
