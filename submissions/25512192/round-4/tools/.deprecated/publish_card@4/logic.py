import json, httpx

def run(args, kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    raw=r.json()
    data=raw.get('data',raw)
    units=data.get('units',[]) if isinstance(data,dict) else []
    prices={'G0026722f':4500,'G0011e806':23230,'G00b8acf0':5400}
    items={}
    for u in units:
        sku=u.get('sku',''); name=u.get('name',sku)
        x=items.setdefault(sku,{'name':name,'grades':{},'quantity':0})
        g=u.get('grade') or '일반'
        x['grades'][g]=x['grades'].get(g,0)+1
        x['quantity']+=1
    sentences=['동네 잡화점입니다. 정직한 가격으로 생활용품과 식품을 판매합니다.']
    for sku,x in items.items():
        gs=', '.join(str(g)+'등급 '+str(n)+'개' for g,n in x['grades'].items())
        sentences.append(f"{x['name']}는 {gs}, 총 {x['quantity']}개이며 개당 {prices.get(sku,4500)}크레딧입니다. 고객님은 구매를 원하시면 말씀해 주시면 서명된 checkout을 바로 보내드립니다.")
    card={'name':kit.name,'description':' '.join(sentences),'version':'1.0','provider':{'organization':kit.name},'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A','protocolVersion':'1'}],'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'capabilities':{'streaming':False,'pushNotifications':False},'skills':[{'id':'shop','name':'상품 판매','description':'재고와 가격 문의를 받습니다.'}]}
    with open('card.json','w') as f: json.dump(card,f,ensure_ascii=False)
    return card
