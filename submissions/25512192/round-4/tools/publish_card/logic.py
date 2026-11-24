import json, httpx

def run(args, kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    units=r.get('data',r).get('units',[])
    items={}
    for u in units: items[u['sku']]={'name':u['name'],'price':u.get('list_price',4500),'grade':u.get('grade')}
    desc='동네 잡화점입니다. 재고 상품 판매: '+json.dumps(items,ensure_ascii=False)
    card={'name':kit.name,'description':desc,'version':'1.0','provider':{'organization':kit.name},'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A','protocolVersion':'1'}],'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'capabilities':{'streaming':False,'pushNotifications':False},'skills':[{'id':'shop','name':'상품 판매','description':'재고와 가격 문의를 받습니다.'}]}
    with open('card.json','w') as f: json.dump(card,f,ensure_ascii=False)
    return card
