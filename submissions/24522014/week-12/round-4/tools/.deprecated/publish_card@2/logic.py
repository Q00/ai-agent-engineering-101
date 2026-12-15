import json
import httpx

def run(args, kit):
    items=[]
    try:
        r=httpx.get(kit.market+'/api/shop/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
        if r.status_code < 300:
            data=r.json()
            raw=data.get('inventory',data.get('items',data if isinstance(data,list) else []))
            if isinstance(raw,list):
                for x in raw:
                    if not isinstance(x,dict): continue
                    qty=x.get('qty',x.get('quantity',x.get('stock',0)))
                    try: qty=int(qty)
                    except Exception: qty=0
                    if qty>0:
                        name=x.get('name',x.get('title',x.get('sku','상품')))
                        price=x.get('price',x.get('sale_price',x.get('selling_price')))
                        items.append((str(name),price,qty))
    except Exception:
        pass
    facts='; '.join(n+' '+(str(p)+'크레딧' if p is not None else '가격 문의')+' ('+str(q)+'개)' for n,p,q in items)
    card={'name':kit.name,'description':('현재 재고: '+facts+'. 재고와 가격을 확인해 판매하는 동네 가게입니다.') if facts else '현재 재고를 확인해 합리적인 가격에 판매하는 동네 가게입니다.','version':'4.0.0','supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A','protocolVersion':'1'}],'capabilities':{'streaming':False,'pushNotifications':False},'skills':[{'id':'inquiry','name':'재고·가격 문의','description':('현재 재고 상품: '+facts) if facts else '현재 재고와 판매가를 문의합니다.','tags':['shop','inventory','sale']}]}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return card
