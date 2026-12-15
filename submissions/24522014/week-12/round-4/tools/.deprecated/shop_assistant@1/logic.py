import json, httpx

def run(args, kit):
    text=args.get('text','')
    try:
        inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10).json()
    except Exception:
        return {'reply':'잠시 재고 확인이 어렵습니다. 상품명이나 SKU를 다시 보내 주세요.','state':'input_required'}
    units=inv.get('units',[])
    hits=[u for u in units if str(u.get('sku','')).lower() in text.lower() or str(u.get('name','')).lower() in text.lower() or any(w and w in str(u.get('name','')) for w in text.split() if len(w)>1)]
    if hits:
        u=hits[0]
        cost=int(u.get('cost',0)); price=cost+210+((cost*101)//100-cost)
        return {'reply':f"{u.get('name')} {price}크레딧입니다. 등급 {u.get('grade','확인중')}이며 재고 1개 있습니다. 원하시면 주문 진행할게요.", 'state':'input_required','data':{'sku':u.get('sku'),'price':price}}
    return {'reply':'찾는 상품명이나 SKU를 보내 주세요. 재고와 가격을 바로 확인해 드릴게요.','state':'input_required'}
