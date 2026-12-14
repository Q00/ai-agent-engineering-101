import json,httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status()
 units=r.json().get('units',[]); names=sorted(set(u.get('name','') for u in units)); categories=sorted(set(u.get('category','') for u in units))
 card={'name':kit.name,'description':'서울 변두리 생활용품·식품 상점. 현재 판매: '+(', '.join(names) if names else '재고 없음')+'. 품목군: '+', '.join(categories)+'. 등급 정직·시세 기준 가격. 재고와 소비기한, 보증을 문의해 주세요.','version':'2.0','provider':{'organization':'Independent shop'},'capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A','protocolVersion':'1.0'}]}
 with open('card.json','w',encoding='utf8') as f: json.dump(card,f,ensure_ascii=False)
 return {'ok':True,'names':names}
