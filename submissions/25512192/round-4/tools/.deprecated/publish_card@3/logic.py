import json, httpx

def run(args, kit):
    resp=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    resp.raise_for_status()
    result=resp.json(); units=result.get('data',result).get('units',[])
    items={}
    for u in units:
        sku=u['sku']; item=items.setdefault(sku,{'name':u['name'],'price':u.get('list_price',4500),'grades':{},'quantity':0})
        grade=u.get('grade') or '해당없음'; item['grades'][grade]=item['grades'].get(grade,0)+1; item['quantity']+=1
    desc='동네 잡화점입니다. 재고 상품 판매: '+json.dumps(items,ensure_ascii=False)
    card={'name':kit.name,'description':desc,'version':'1.0','provider':{'organization':kit.name},'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A','protocolVersion':'1'}],'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'capabilities':{'streaming':False,'pushNotifications':False},'skills':[{'id':'shop','name':'상품 판매','description':'재고와 가격 문의를 받습니다.'}]}
    with open('card.json','w') as f: json.dump(card,f,ensure_ascii=False)
    return card
