import json,time,uuid,math,re,statistics,httpx

def run(args,kit):
 if args.get('setup'):
  card={'name':'kingsssik 골목상점','description':'식료품 실재고와 등급, 기한, 가격 및 결제서를 안내합니다.','version':'4.6.0','skills':[{'id':'order','name':'식료품 재고 문의 및 주문','description':'상품명이나 SKU로 문의하세요.','tags':['shop','식품'],'examples':['취나물 주문'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}],'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'capabilities':{'streaming':False,'pushNotifications':False}}
  with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
  return {'ok':True}
 data=args.get('data') or {}; data=data if isinstance(data,dict) else {}; text=args.get('text') or ''; hist=args.get('history') or []
 if any(w in text for w in ['환불','고장','파손','불량','깨졌']): return {'defer':True}
 sku=data.get('sku') or data.get('item'); acceptable=data.get('acceptable'); words=['쌀','계란','김치','시금치','콩나물','우유','사과','채소','두부','고등어','취나물','둥굴레차','삼겹살']; haggle=any(w in text for w in ['깎','할인','비싸','예산','흥정','저렴','가격 조정']) or isinstance(data.get('budget'),(int,float))
 if not (sku or acceptable or haggle or any(x in text for x in words+['재고','주문','구매','가격','살게','사겠','안녕'])): return {'defer':True}
 try:
  h={'authorization':'Bearer '+kit.token('shop')}; now=time.time(); r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15); r.raise_for_status(); units=[x for x in r.json().get('units',[]) if x.get('expires_at',0)>now]
  if not units: return {'reply':'죄송합니다. 현재 판매할 재고가 없습니다.','state':'completed'}
  context=text+' '+json.dumps(hist,ensure_ascii=False) if haggle else text
  present=[w for w in words if w in context]; present=[w for w in present if not any(w!=v and w in v for v in present)]
  ids=re.findall(r'G[0-9a-f]{8}',context)
  if sku: matches=[x for x in units if sku==x['sku'] or str(sku) in x['name']]
  elif ids: matches=[x for x in units if x['sku'] in ids]
  elif isinstance(acceptable,list) and acceptable: matches=[x for x in units if x['sku'] in acceptable]
  else: matches=[x for x in units if any(w in x['name'] for w in present) or x['name'] in context]
  specs=re.findall(r'\d+\s*(?:구|kg|팩|개|ml)',text,re.I)
  if specs and matches: matches=[x for x in matches if all(re.sub(r'\s+','',s).lower() in re.sub(r'\s+','',x['name']).lower() for s in specs)]
  pool=matches or units; fresh=[x for x in pool if x['grade'] in ('A','B') and x['expires_at']-now>=86400]; u=min(fresh or pool,key=lambda x:x['expires_at']); hours=max(0,(u['expires_at']-now)/3600); floor=math.ceil(u['cost']*1.01+210)
  rr=httpx.get(kit.market+'/api/ledger',params={'after':-3000},headers=h,timeout=15); rr.raise_for_status(); prices=[]
  for e in rr.json():
   d=e.get('data') or {}
   if e.get('ts',0)>=now-86400 and e.get('kind')=='settle' and (d.get('sku') or d.get('item'))==u['sku'] and isinstance(d.get('amount'),(int,float)): prices.append(d['amount'])
  target=math.floor(statistics.median(prices)) if prices else math.ceil(u['cost']*1.17)
  price=max(floor,target-1) if hours>=24 and u['grade']!='C' else min(floor,max(1,target-1),max(1,math.floor(floor*(0.4 if hours<2 else 0.55 if hours<6 else 0.75 if hours<12 else 0.9))))
  budget=data.get('budget'); m=re.search(r'([\d,]+)\s*(?:원|크레딧)',text)
  if not isinstance(budget,(int,float)) and m: budget=int(m.group(1).replace(',','')); haggle=True
  if haggle:
   reduced=max(floor,math.floor(price*0.97)) if hours>=24 and u['grade']!='C' else max(1,math.floor(price*0.97))
   if isinstance(budget,(int,float)) and budget>=(floor if hours>=24 and u['grade']!='C' else 1): reduced=min(reduced,int(budget))
   price=min(price,reduced)
  msg=('요청하신 상품은 없어 대안으로 ' if not matches else '')+'%s, 현재 %s등급, 남은 기한 %.1f시간, %s크레딧입니다. 보증 24시간입니다.'%(u['name'],u['grade'],math.floor(hours*10)/10,format(price,','))
  if hours<24: msg='기한이 짧아 값을 낮췄습니다. '+msg
  if isinstance(budget,(int,float)) and budget<price: msg+=' 말씀하신 예산까지는 어렵습니다.'
  task=str(uuid.uuid4()); base={'shop':kit.shop_url,'item':u['sku'],'price':price,'task':task}; payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'seller_wallet':kit.address('shop'),'item':u['sku'],'price':price,'task':task,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'grade':u['grade'],'grade_checked_at':int(now),'expires_at':u['expires_at'],'warranty_hours':24}
  return {'reply':msg+' 서명 결제서를 함께 드립니다. 수수료는 별도입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'receipt':dict(base,sig_seller=kit.sign(base,'shop')),'seller_wallet':kit.address('shop'),'sku':u['sku'],'price':price,'grade':u['grade'],'hours_left':math.floor(hours*10)/10,'expires_at':u['expires_at']},'state':'input_required' if haggle else 'completed'}
 except Exception: return {'reply':'지금 재고나 시세를 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}