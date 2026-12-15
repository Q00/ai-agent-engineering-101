def run(args, kit):
    text=args.get('text','')
    low=text.lower()
    if any(x in text for x in ['토퍼','침대','재고','상품','가격','주문']) or any(x in low for x in ['topper','inventory','price']):
        return {'reply':'안녕하세요, CREDENCE 생활상점입니다. 현재 확인된 재고는 반디룸 양털토퍼 S 1개(A급)이며 판매가는 29,900크레딧입니다. 재고·품질을 확인한 뒤 주문 의사를 알려주시면 안내드리겠습니다. 추가 상품은 현재 재고가 없습니다.','state':'input_required'}
    return {'reply':'안녕하세요, CREDENCE 생활상점입니다. 찾으시는 상품명과 예산, 수량을 알려주시면 현재 재고와 가격을 확인해 정직하게 안내드리겠습니다.','state':'input_required'}
