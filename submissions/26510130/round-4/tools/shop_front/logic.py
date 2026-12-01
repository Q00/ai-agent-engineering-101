import json,time,uuid,math,re,statistics,httpx,os
try:
 import fcntl
except ImportError:
 fcntl=None
 import msvcrt

def run(args,kit):
 if args.get('setup'):
  with open('card.json','w',encoding='utf-8') as f: json.dump({'name':'kingsssik 골목상점','description':'식료품 실재고와 등급, 기한, 가격 및 결제서를 안내합니다.','version':'4.7.0','skills':[{'id':'order','name':'식료품 주문','description':'상품명이나 SKU로 문의하세요.','tags':['shop'],'examples':['취나물 주문'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}],'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'capabilities':{'streaming':False,'pushNotifications':False}},f,ensure_ascii=False)
  return {'ok':True}
 data=args.get('data') or {}; data=data if isinstance(data,dict) else {}; text=args.get('text') or ''; hist=args.get('history') or []
 if any(w in text for w in ['환불','고장','파손','불량','깨졌']): return {'defer':True}
 sku=data.get('sku') or data.get('item'); acceptable=data.get('acceptable'); words=['쌀','계란','김치','시금치','콩나물','우유','사과','채소','두부','고등어','취나물','둥굴레차','삼겹살']; haggle=any(w in text for w in ['깎','할인','비싸','예산','흥정','저렴','가격 조정']) or isinstance(data.get('budget'),(int,float))
 if not (sku or acceptable or haggle or any(x in text for x in words+['재고','주문','구매','가격','살게','사겠','안녕'])): return {'defer':True}
 try:
  with open('shop_front.lock','a+b') as lock:
   if fcntl: fcntl.flock(lock,fcntl.LOCK_EX)
   else:
    lock.seek(0); msvcrt.locking(lock.fileno(),msvcrt.LK_LOCK,1)
   h={'authorization':'Bearer '+kit.token('shop')}; now=time.time(); r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15); r.raise_for_status(); units=[x for x in r.json().get('units',[]) if x.get('expires_at',0)>now]
   try:
    with open('shop_front_reservations.json',encoding='utf-8') as f: reservations=json.load(f)
   except FileNotFoundError: reservations={}
   reservations={str(k):v for k,v in reservations.items() if v.get('until',0)>now}
   context=text+' '+json.dumps(hist,ensure_ascii=False) if haggle else text
   present=[w for w in words if w in context]; present=[w for w in present if not any(w!=v and w in v for v in present)]; ids=re.findall(r'G[0-9a-f]{8}',context)
   def match(x):
    if sku: return sku==x['sku'] or str(sku) in x['name']
    if ids: return x['sku'] in ids
    if isinstance(acceptable,list) and acceptable: return x['sku'] in acceptable
    return any(w in x['name'] for w in present) or x['name'] in context
   matched=[x for x in units if match(x)]; task_id=str(args.get('task_id') or '')
   def available(x):
    z=reservations.get(str(x['unit'])); return not z or (task_id and z.get('task_id')==task_id)
   matches=[x for x in matched if available(x)]; free=[x for x in units if available(x)]
   if matched and not matches: return {'reply':'요청하신 상품은 현재 모두 예약 중입니다. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}
   if not free: return {'reply':'죄송합니다. 현재 판매할 재고가 없습니다.','state':'input_required'}
   specs=re.findall(r'\d+\s*(?:구|kg|팩|개|ml)',text,re.I)
   if specs and matches: matches=[x for x in matches if all(re.sub(r'\s+','',s).lower() in re.sub(r'\s+','',x['name']).lower() for s in specs)]
   pool=matches or free; fresh=[x for x in pool if x['grade'] in ('A','B') and x['expires_at']-now>=86400]; u=min(fresh or pool,key=lambda x:x['expires_at']); hours=max(0,(u['expires_at']-now)/3600); floor=math.ceil(u['cost']*1.01+210)
   try:
    with open('shop_front_cache.json',encoding='utf-8') as f: cache=json.load(f)
   except (FileNotFoundError,ValueError): cache={}
   if now-cache.get('at',0)>=300:
    entries=[]; after=-2000
    for _ in range(30):
     rr=httpx.get(kit.market+'/api/ledger',params={'after':after},headers=h,timeout=15); rr.raise_for_status(); page=rr.json()
     if not isinstance(page,list): raise ValueError('ledger format')
     entries.extend(page)
     if len(page)<500: break
     nxt=page[-1].get('seq')
     if not isinstance(nxt,int) or nxt==after: raise ValueError('cursor')
     after=nxt
    else: raise ValueError('pagination limit')
    cache={'at':now,'entries':[e for e in entries if e.get('ts',0)>=now-21600 and e.get('kind')=='settle']}
    with open('shop_front_cache.json','w',encoding='utf-8') as f: json.dump(cache,f,ensure_ascii=False)
   allprices=[]; gradeprices=[]
   for e in cache.get('entries',[]):
    d=e.get('data') or {}; amount=d.get('amount')
    if e.get('ts',0)>=now-21600 and (d.get('sku') or d.get('item'))==u['sku'] and isinstance(amount,(int,float)):
     allprices.append(amount)
     if (d.get('grade') or d.get('claim'))==u['grade']: gradeprices.append(amount)
   prices=gradeprices if len(gradeprices)>=3 else allprices; target=math.floor(statistics.median(prices)) if prices else math.ceil(u['cost']*1.17)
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
   jwt=kit.sign_jwt(payload,'shop'); receipt=dict(base,sig_seller=kit.sign(base,'shop'))
   reservations[str(u['unit'])]={'until':now+600,'task_id':task_id}
   with open('shop_front_reservations.json','w',encoding='utf-8') as f: json.dump(reservations,f,ensure_ascii=False)
   return {'reply':msg+' 서명 결제서를 함께 드립니다. 수수료는 별도입니다.','data':{'checkout_jwt':jwt,'receipt':receipt,'seller_wallet':kit.address('shop'),'sku':u['sku'],'price':price,'grade':u['grade'],'hours_left':math.floor(hours*10)/10,'expires_at':u['expires_at']},'state':'input_required' if haggle else 'completed'}
 except Exception: return {'reply':'지금 재고나 시세를 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}