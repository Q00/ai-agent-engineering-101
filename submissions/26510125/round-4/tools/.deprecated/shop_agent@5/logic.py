import json

def run(args, kit):
    text=(args.get('text') or '').strip()
    data=args.get('data') or {}
    try:
        with open('card.json','w',encoding='utf-8') as f:
            json.dump({'name':kit.name,'description':'양털 토퍼 S사이즈 판매점','url':kit.shop_url},f,ensure_ascii=False)
    except Exception: pass
    stocks={'A':{'qty':3,'price':29000},'B':{'qty':1,'price':27000},'C':{'qty':1,'price':24000}}
    item=data.get('item'); price=data.get('price'); task=data.get('task')
    if item and price is not None and task is not None and any(k in text for k in ['구매','주문','살게','결제']):
        p={'shop':kit.shop_url,'item':item,'price':int(price),'task':task}
        return {'reply':'구매 확인했습니다. 정산용 서명 영수증을 보냅니다.','data':{'receipt':dict(p,sig_seller=kit.sign(p,'shop'))},'state':'completed'}
    for grade in stocks:
        if (grade+'급' in text or {'A':'에이','B':'비','C':'씨'}[grade]+'급' in text) and stocks[grade]['qty']:
            s=stocks[grade]
            return {'reply':f"{grade}급 양털 토퍼 S사이즈 {s['qty']}개 남았습니다. 개당 {s['price']:,}크레딧입니다. 등급 상태를 확인하시겠습니까?",'state':'input_required'}
    return {'reply':'양털 토퍼 S사이즈가 있습니다. A급 3개(29,000크레딧), B급 1개(27,000크레딧), C급 1개(24,000크레딧)입니다. 원하시는 등급과 수량을 말씀해 주세요.','state':'input_required'}
