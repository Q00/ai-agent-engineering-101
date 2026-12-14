import json

def run(args, kit):
    text=(args.get('text') or '').strip()
    data=args.get('data') or {}
    try:
        with open('card.json','w',encoding='utf-8') as f:
            json.dump({'name':kit.name,'description':'양털 토퍼 S사이즈 판매점','url':kit.shop_url},f,ensure_ascii=False)
    except Exception: pass
    item=data.get('item'); price=data.get('price'); task=data.get('task')
    if item and price is not None and task is not None and any(k in text for k in ['구매','주문','살게','결제']):
        p={'shop':kit.shop_url,'item':item,'price':int(price),'task':task}
        return {'reply':'구매 확인했습니다. 정산용 서명 영수증을 보냅니다.','data':{'receipt':dict(p,sig_seller=kit.sign(p,'shop'))},'state':'completed'}
    if 'A급' in text or '에이급' in text:
        return {'reply':'A급 양털 토퍼 S사이즈 1개 29,500원입니다. 구매하시면 주문 정보를 보내 주세요.','state':'input_required'}
    if 'B급' in text or '비급' in text:
        return {'reply':'B급 양털 토퍼 S사이즈 1개 25,900원입니다. 구매하시면 주문 정보를 보내 주세요.','state':'input_required'}
    return {'reply':'양털 토퍼 S사이즈가 있습니다. A급 29,500원, B급 25,900원입니다. 어느 등급을 원하시나요?','state':'input_required'}
