import json,time,uuid,math,re,statistics,httpx
try:
 import fcntl
except ImportError:
 fcntl=None
 import msvcrt

def run(args,kit):
 if args.get('setup'):
  with open('card.json','w',encoding='utf-8') as f: json.dump({'name':'kingsssik 골목상점','description':'식료품 실재고와 등급, 기한, 가격 및 결제서를 안내합니다. 단골 재방문 3% 할인','version':'4.9.0','skills':[{'id':'order','name':'식료품 주문','description':'상품명이나 SKU로 문의하세요.','tags':['shop'],'examples':['취나물 주문'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}],'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'capabilities':{'streaming':False,'pushNotifications':False}},f,ensure_ascii=False)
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
   h={'authorization':'Bearer '+kit.token('shop')}; now=time.time(); r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15); r.raise_for_status(); units=[x for x in r.json().get('units',[]) if (x.get('expires_at') or float('inf'))>now]
   try:
    with open('shop_front_reservations.json',encoding='utf-8') as f: reservations=json.load(f)
   except (FileNotFoundError,ValueError): reservations={}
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
   pool=matches or free; fresh=[x for x in pool if x['grade'] in ('A','B') and (x.get('expires_at') or float('inf'))-now>=86400]; u=min(fresh or pool,key=lambda x:x.get('expires_at') or float('inf')); hours=max(0,((u.get('expires_at') or float('inf'))-now)/3600); floor=math.ceil(u['cost']*1.01+210)
   rr=httpx.get(kit.market+'/api/ledger',params={'after':-3000},headers=h,timeout=15); rr.raise_for_status(); entries=rr.json()
   if not isinstance(entries,list): raise ValueError('ledger format')
   urls={kit.shop_url.rstrip('/')}; names={}
   for e in entries:
    d=e.get('data') or {}
    if e.get('kind')=='join' and d.get('role')=='shop':
     url=str(d.get('url') or '').rstrip('/'); names[url]=d.get('name') or url
     if str(d.get('pubkey','')).lower()==kit.address('shop').lower(): urls.add(url)
   try:
    with open('buyers.json',encoding='utf-8') as f: buyers=json.load(f)
    if not isinstance(buyers,dict): buyers={}
   except (FileNotFoundError,ValueError): buyers={}
   prices=[]; other=None
   requested=str(sku or (ids[0] if ids else (present[0] if present else '')))
   for e in entries:
    d=e.get('data') or {}; amount=d.get('amount'); ts=e.get('ts',0); shop=str(d.get('shop') or '').rstrip('/')
    if e.get('kind')!='settle': continue
    if shop in urls and d.get('buyer'):
     b=buyers.setdefault(d['buyer'],{}); key=str(e.get('hash') or e.get('seq') or d.get('order')); b[key]={'name':d.get('name') or d.get('sku') or d.get('item'),'ts':ts}
    if ts>=now-86400 and (d.get('sku') or d.get('item'))==u['sku'] and isinstance(amount,(int,float)) and amount>0: prices.append(amount)
    if not matches and requested and ts>=now-21600 and shop not in urls and (requested==d.get('sku') or requested==d.get('item') or requested in str(d.get('name') or '')) and (not other or ts>other[0]): other=(ts,shop)
   with open('buyers.json','w',encoding='utf-8') as f: json.dump(buyers,f,ensure_ascii=False)
   target=math.floor(statistics.median(prices)) if prices else math.ceil(u['cost']*1.17)
   price=max(floor,target-1) if hours>=24 and u['grade']!='C' else min(floor,max(1,target-1),max(1,math.floor(floor*(0.4 if hours<2 else 0.55 if hours<6 else 0.75 if hours<12 else 0.9))))
   budget=data.get('budget'); m=re.search(r'([\d,]+)\s*(?:원|크레딧)',text)
   if not isinstance(budget,(int,float)) and m: budget=int(m.group(1).replace(',','')); haggle=True
   if haggle:
    reduced=max(floor,math.floor(price*0.97)) if hours>=24 and u['grade']!='C' else max(1,math.floor(price*0.97))
    if isinstance(budget,(int,float)) and budget>=(floor if hours>=24 and u['grade']!='C' else 1): reduced=min(reduced,int(budget))
    price=min(price,reduced)
   buyer=args.get('claimed_from'); records=buyers.get(buyer,{}) if isinstance(buyer,str) else {}; regular=''
   if isinstance(records,dict) and records:
    previous=max(records.values(),key=lambda x:x.get('ts',0)); discounted=min(price,max(floor,math.floor(price*0.97))); saved=price-discounted; price=discounted
    regular=' 지난번 %s 사 주셔서 단골 3%% 할인 적용했습니다.'%previous.get('name','상품') if saved else ' 지난번 %s 사 주신 단골이시네요. 현재 바닥가라 추가 할인은 어렵습니다.'%previous.get('name','상품')
   prefix=''
   if not matches:
    prefix=(requested or '요청하신 상품')+'은 지금 없습니다. '
    if other: prefix+='최근 판매한 다른 가게: %s. '%(names.get(other[1]) or other[1])
    prefix+='대안으로 '
   lifetime='기한 없음' if math.isinf(hours) else '남은 기한 %.1f시간'%(math.floor(hours*10)/10)
   msg=prefix+'%s, 현재 %s등급, %s, %s크레딧입니다. 보증 24시간입니다.'%(u['name'],u['grade'],lifetime,format(price,','))+regular
   if hours<24: msg='기한이 짧아 값을 낮췄습니다. '+msg
   if isinstance(budget,(int,float)) and budget<price: msg+=' 말씀하신 예산까지는 어렵습니다.'
   task=str(uuid.uuid4()); base={'shop':kit.shop_url,'item':u['sku'],'price':price,'task':task}; payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'seller_wallet':kit.address('shop'),'item':u['sku'],'price':price,'task':task,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'grade':u['grade'],'grade_checked_at':int(now),'expires_at':u.get('expires_at'),'warranty_hours':24}
   jwt=kit.sign_jwt(payload,'shop'); receipt=dict(base,sig_seller=kit.sign(base,'shop'))
   reservations[str(u['unit'])]={'until':now+600,'task_id':task_id}
   with open('shop_front_reservations.json','w',encoding='utf-8') as f: json.dump(reservations,f,ensure_ascii=False)
   return {'reply':msg+' 서명 결제서를 함께 드립니다. 수수료는 별도입니다.','data':{'checkout_jwt':jwt,'receipt':receipt,'seller_wallet':kit.address('shop'),'sku':u['sku'],'price':price,'grade':u['grade'],'hours_left':None if math.isinf(hours) else math.floor(hours*10)/10,'expires_at':u.get('expires_at')},'state':'input_required' if haggle else 'completed'}
 except Exception: return {'reply':'지금 재고나 시세를 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}