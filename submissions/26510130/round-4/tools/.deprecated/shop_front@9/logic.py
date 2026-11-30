import json,time,uuid,math,re,httpx

def run(args,kit):
 if args.get('setup'):
  card={'name':'kingsssik 골목상점','description':'계란, 총각김치, 시금치 등 실재고 식료품을 판매합니다. 등급·기한·가격과 서명 결제서를 안내합니다.','version':'4.0.0','skills':[{'id':'order','name':'식료품 재고 문의 및 주문','description':'상품명이나 SKU로 문의하세요.','tags':['shop','쌀','김치','시금치','식품'],'examples':['시금치 주문할게요'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}], 'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'capabilities':{'streaming':False,'pushNotifications':False}}
  with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
  return {'ok':True}
 data=args.get('data') or {}
 if not isinstance(data,dict): data={}
 text=args.get('text') or ''; sku=data.get('sku') or data.get('item'); acceptable=data.get('acceptable')
 words=['쌀','계란','김치','시금치','콩나물','우유','사과','채소','두부','고등어']
 if not (sku or acceptable or any(x in text for x in words+['재고','주문','구매','가격','살게','사겠','안녕'])): return {'defer':True}
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); now=time.time()
  units=[x for x in r.json().get('units',[]) if x.get('expires_at',0)>now]
  if not units: return {'reply':'죄송합니다. 현재 판매할 재고가 없습니다.','state':'completed'}
  matches=[x for x in units if (sku and (sku==x['sku'] or str(sku) in x['name'])) or (isinstance(acceptable,list) and x['sku'] in acceptable) or any(w in text and w in x['name'] for w in words) or x['sku'] in text or x['name'] in text]
  specs=re.findall(r'\d+\s*(?:구|kg|팩|개|ml|mL)',text,re.I)
  if specs and matches:
   exact=[x for x in matches if all(re.sub(r'\s+','',s).lower() in re.sub(r'\s+','',x['name']).lower() for s in specs)]
   if exact: matches=exact
   else: matches=[]
  u=(matches or units)[0]; hours=max(0,(u['expires_at']-now)/3600); storage=u['cost']*0.005*max(0,(now-u['supplied_at'])/3600)
  floor=math.ceil((u['cost']+storage+210)/0.99); price=max(math.ceil(u['cost']*(1.15 if hours<24 else 1.35)),floor)
  msg=('요청하신 상품이 없다면 대안으로 ' if not matches else '')+'%s, 현재 %s등급, 남은 기한 %.1f시간, 상품값 %s크레딧입니다. 시장 수수료는 별도입니다.'%(u['name'],u['grade'],math.floor(hours*10)/10,format(price,','))
  task=str(uuid.uuid4()); base={'shop':kit.shop_url,'item':u['sku'],'price':price,'task':task}
  payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'seller_wallet':kit.address('shop'),'item':u['sku'],'price':price,'task':task,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u['cert'],'grade':u['grade'],'grade_checked_at':int(now),'expires_at':u['expires_at'],'warranty_hours':0}
  if isinstance(data.get('budget'),(int,float)) and data['budget']<price: msg+=' 말씀하신 예산보다 상품값이 높습니다.'
  return {'reply':msg+' 서명 결제서의 grade는 재고 조회 당시 등급이며 도매 원본 cert는 그대로입니다. 재고는 변동될 수 있습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'receipt':dict(base,sig_seller=kit.sign(base,'shop')),'seller_wallet':kit.address('shop'),'sku':u['sku'],'price':price,'grade':u['grade'],'hours_left':math.floor(hours*10)/10,'expires_at':u['expires_at']},'state':'completed'}
 except Exception: return {'reply':'지금 재고를 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'completed'}