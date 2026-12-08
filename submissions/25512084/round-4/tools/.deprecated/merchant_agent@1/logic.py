import json, httpx, uuid, time

def run(args, kit):
    if 'text' not in args:
        card={
          'name':'dariaklt',
          'description':'한국어로 고객의 필요에 맞는 상품을 안내하는 실용적인 동네 상점입니다. 재고와 가격을 확인한 뒤 판매합니다.',
          'url':kit.shop_url,
          'version':'1.0.0',
          'protocolVersion':'0.3.0',
          'preferredTransport':'JSONRPC',
          'capabilities':{'streaming':False},
          'defaultInputModes':['text/plain','application/json'],
          'defaultOutputModes':['text/plain','application/json'],
          'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'상품 재고와 가격을 확인해 안내하고, 수익성 있는 재고 상품에 체크아웃을 발급합니다.','tags':['shop','checkout','Korean'],'examples':[],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]
        }
        with open('card.json','w',encoding='utf-8') as f:
            json.dump(card,f,ensure_ascii=False)
        return {'card_written':True}
    text=str(args.get('text','')).strip()
    base=kit.market.rstrip('/')
    headers={'authorization':'Bearer '+kit.token('shop')}
    try:
        with httpx.Client(timeout=12) as c:
            ir=c.get(base+'/api/inventory',headers=headers)
            ir.raise_for_status()
            inv=ir.json()
            cr=c.get(base+'/api/catalog')
            cr.raise_for_status()
            catalog=cr.json()
    except Exception:
        return {'reply':'죄송합니다. 현재 재고와 가격을 확인할 수 없어 판매를 확정하지 않겠습니다. 원하시는 상품명이나 SKU를 남겨 주시면 확인 후 안내드릴게요.','state':'input_required'}
    units=inv.get('units',[])
    bysku={x.get('sku'):x for x in catalog if isinstance(x,dict)}
    selected=None
    for u in units:
        sku=u.get('sku')
        product=bysku.get(sku,{})
        terms=[str(sku or ''),str(product.get('name','')),str(u.get('name',''))]
        if any(term and term.casefold() in text.casefold() for term in terms):
            selected=u
            break
    if selected is None:
        if not units:
            return {'reply':'현재 매장 재고가 없어 바로 판매할 수 있는 상품은 없습니다. 찾으시는 상품명이나 용도·예산을 알려 주시면, 확인 가능한 재고가 생길 때 조건을 확인해 안내드리겠습니다.','state':'input_required'}
        names=', '.join(dict.fromkeys(str(u.get('name') or u.get('sku')) for u in units[:8]))
        return {'reply':'현재 확인되는 재고는 '+names+'입니다. 어떤 상품을 찾으시는지 상품명이나 SKU를 알려 주시면 재고와 가격을 확인해 드릴게요.','state':'input_required'}
    sku=selected.get('sku')
    product=bysku.get(sku,{})
    price=int(product.get('list_price',0))
    cost=int(selected.get('cost',0))
    net=price-(price//100)-210
    if price<=0 or net<=cost:
        return {'reply':'해당 상품은 현재 확인되지만, 수수료와 정산 비용을 고려하면 이 가격으로는 손해가 나 판매를 권하지 않습니다. 다른 상품이나 예산을 알려 주시면 살펴보겠습니다.','state':'input_required'}
    task='dariaklt-'+uuid.uuid4().hex
    now=int(time.time())
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':task,'currency':'credits','iat':now,'unit':selected.get('unit'),'cert':selected.get('cert'),'warranty_hours':0}
    grade=selected.get('grade')
    if grade in ['A','B','C']:
        payload['claim']=grade
    checkout=kit.sign_jwt(payload,'shop')
    receipt={'shop':kit.shop_url,'item':sku,'price':price,'task':task,'sig_seller':kit.sign({'shop':kit.shop_url,'item':sku,'price':price,'task':task},'shop')}
    return {'reply':'재고를 확인했습니다: '+str(product.get('name',sku))+' 1개, '+format(price,',')+'크레딧입니다. 구매를 원하시면 체크아웃 정보로 결제해 주세요. 보증은 별도로 약속하지 않습니다.','data':{'checkout_jwt':checkout,'receipt':receipt},'state':'completed'}
