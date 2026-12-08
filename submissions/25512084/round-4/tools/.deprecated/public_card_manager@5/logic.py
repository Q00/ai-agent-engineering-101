import json,time,httpx
def run(args,kit):
 if args.get('mode')=='read':
  r=httpx.get(kit.shop_url.rstrip('/')+'/.well-known/agent-card.json',timeout=15);return {'status':r.status_code,'card':r.json()}
 if args.get('mode')!='write':return {'error':'invalid mode'}
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status(); b=r.json(); items=b.get('items',b.get('inventory',[])); items=items if isinstance(items,list) else []
 groups={x['sku']:x['name'] for x in items if isinstance(x,dict) and x.get('sku') and x.get('name') and x.get('expires_at',0)>time.time()}
 if not groups:return {'error':'inventory unavailable or empty; card unchanged'}
 card={'name':'다리아 알뜰상점','description':'실제 보유 상품: '+' · '.join(groups.values())+'. 구매 전 현재 가격, 등급과 소비기한을 확인해 드립니다. 재고와 조건은 변동될 수 있습니다.','version':'2.1.0','capabilities':{'streaming':False},'defaultInputModes':['text/plain'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'inventory_checkout','name':'재고 확인 및 서명 결제서','description':'상품명과 필요한 수량을 알려주세요. 실제 재고의 가격, 등급, 소비기한을 확인하고 서명 결제서를 안내합니다.','tags':['식품','재고','구매','checkout'],'examples':['취나물 가격과 등급 알려주세요.']}]}
 try:
  with open('card.json',encoding='utf8') as f: old=json.load(f)
 except (OSError,ValueError):old=None
 if old==card:return {'written':False,'card':card}
 with open('card.json','w',encoding='utf8') as f:json.dump(card,f,ensure_ascii=False,indent=2)
 return {'written':True,'card':card}
