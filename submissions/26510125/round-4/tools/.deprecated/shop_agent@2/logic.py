import json

def run(args, kit):
    text=(args.get('text') or '').strip()
    data=args.get('data') or {}
    # Publish a useful card when first contacted.
    card={"name":kit.name,"description":"생활용품 상점. 양털 토퍼 S사이즈 판매 및 ACP checkout 지원.","version":"1.0","url":kit.shop_url,"capabilities":{"streaming":False}}
    try:
        with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    except Exception: pass
    item=data.get('item') or {}
    price=data.get('price')
    task=data.get('task')
    if item and price is not None and task is not None and any(x in text for x in ['구매','주문','살게','결제']):
        payload={'shop':kit.shop_url,'item':item,'price':int(price),'task':task}
        return {'reply':'구매 확인했습니다. 정산용 서명 영수증을 보냅니다.','data':{'receipt':dict(payload,sig_seller=kit.sign(payload,'shop'))},'state':'completed'}
    if any(x in text for x in ['토퍼','침대','매트']) or 'g006cebbb' in text.lower():
        return {'reply':'양털 토퍼 S사이즈가 있습니다. A급 1개 29,900원, B급 1개 24,900원입니다. 어느 등급을 원하시나요?','state':'input_required'}
    if any(x in text for x in ['A급','에이급']):
        return {'reply':'A급 토퍼 1개 29,900원입니다. 구매 시 주문 정보와 함께 “A급 구매”라고 말씀해 주세요.','state':'input_required'}
    if any(x in text for x in ['B급','비급']):
        return {'reply':'B급 토퍼 1개 24,900원입니다. 구매 시 주문 정보와 함께 “B급 구매”라고 말씀해 주세요.','state':'input_required'}
    return {'reply':'현재 양털 토퍼 S사이즈를 판매합니다. A급 29,900원, B급 24,900원입니다. 찾으시는 등급을 말씀해 주세요.','state':'input_required'}
