import uuid

def run(args, kit):
    text=str(args.get('text',''))
    sku='G00b8acf0'
    price=5400
    if not any(x in text for x in ['생수','몽베스트',sku]):
        return {'reply':'안녕하세요. 현재 판매 가능한 상품은 [본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)입니다. 상품명을 포함해 다시 문의해 주세요.','state':'input_required'}
    task='task-'+(args.get('task_id') or uuid.uuid4().hex)
    payload={'shop':kit.name,'item':sku,'price':price,'task':task}
    receipt=dict(payload,sig_seller=kit.sign(payload,'shop'))
    return {'reply':'재고 확인 완료했습니다. [본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩) 1개 가격은 5,400크레딧입니다. 아래 서명 영수증으로 체크아웃을 진행할 수 있습니다. 정산 확인 전에는 판매 완료로 처리하지 않습니다.','data':{'receipt':receipt,'sku':sku,'price':price,'shop_url':kit.shop_url},'state':'completed'}