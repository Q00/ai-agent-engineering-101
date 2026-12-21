import os,json,time,hashlib,math,re,datetime,sqlite3,httpx

def run(args,kit):
 root='data/test_reservations' if kit.testing else 'data/reservations';os.makedirs(root,exist_ok=True)
 task=args.get('task_id');text=str(args.get('text') or '');data=args.get('data') if isinstance(args.get('data'),dict) else {}
 def out(msg,state='input_required',data=None):
  r={'reply':msg,'state':state}
  if data is not None:r['data']=data
  return r
 if not isinstance(task,str) or not task:return out('주문 식별자를 확인해 주세요.')
 # Buyer kits may return the signed mandate bundle for final settlement.
 if all(k in data for k in ('order','checkout_jwt','checkout_mandate','payment_mandate')):
  if kit.testing:return out('결제를 접수했어요.', 'completed', {'settled':True})
  try:
   sr=httpx.post(kit.market+'/api/settle',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={k:data[k] for k in ('order','checkout_jwt','checkout_mandate','payment_mandate')},timeout=15)
   sr.raise_for_status(); body=sr.json() if sr.content else {'settled':True}
   return out('결제를 접수했어요.', 'completed', body)
  except Exception:return out('결제 위임 확인이 잠시 지연되고 있어요. 같은 결제 자료로 다시 부탁드려요.')
 lock=root+'/task-'+hashlib.sha256(task.encode()).hexdigest()+'.lock'
 try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
 except FileExistsError:return out('주문을 처리 중이에요. 잠시 뒤 다시 부탁드려요.')
 try:
  if not kit.testing:
   with open('data/conversations.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'ts':int(time.time()),'claimed_from_unverified':args.get('claimed_from'),'task_id':task,'context_id':args.get('context_id'),'text':text[:5000]},ensure_ascii=False)+'\n')
  if re.search(r'주문\s*확정',text):
   m=re.search(r'^\s*(.+?)\s+(\d+)\s*(개|봉|병|팩|상자|포)\s*주문\s*확정',text)
   if not m or not 1<=int(m.group(2))<=100:
    return out('주문할 품목과 수량을 적어 주세요. 예: 쌀 2kg 1개 주문 확정')
   item=m.group(1).strip(); qty=int(m.group(2)); unit=m.group(3)
   if not kit.testing:
    with open('data/conversations.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'ts':int(time.time()),'type':'order_pending','claimed_from_unverified':args.get('claimed_from'),'task_id':task,'context_id':args.get('context_id'),'item':item,'quantity':qty,'unit':unit},ensure_ascii=False)+'\n')
   r=out(f'주문 접수했어요: {item} {qty}{unit}. 매입 가능 여부를 확인하고 안내드릴게요.', 'completed')
   r['wake']=True;r['why']='확정 주문 확인 필요'
   return r
  try:
   if kit.testing:inv=args.get('_inventory',{'units':[]})
   else:
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=12);r.raise_for_status();inv=r.json()
   units=inv['units'];assert isinstance(units,list)
  except Exception:return out('재고 확인이 잠시 지연되고 있어요.')
  now=time.time(); grade=data.get('grade') or data.get('claim');m=re.search(r'(?i)([ABC])\s*등급',text)
  if not grade and m:grade=m.group(1).upper()
  price=data.get('price');m=re.search(r'([0-9][0-9,]*)\s*(?:크레딧|credits|원)',text,re.I)
  if price is None and m:price=int(m.group(1).replace(',',''))
  if price is not None:
   try:price=int(price)
   except (ValueError,TypeError):return out('가격을 확인해 주세요.')
  sku=data.get('sku') or data.get('item');order=data.get('order') if isinstance(data.get('order'),dict) else None
  if order:
   acceptable=order.get('acceptable');oid=order.get('order')
   if not oid or not isinstance(acceptable,list) or not acceptable or not isinstance(order.get('expires'),(int,float)) or order['expires']<=now:return out('주문번호와 유효기간을 확인해 주세요.')
  else:
   oid=None
   if not sku:
    candidates={}
    for u in units:
     if not isinstance(u,dict) or not u.get('sku'):continue
     name=str(u.get('name') or '');words=re.findall(r'[가-힣]{2,}|[A-Za-z0-9]+',name)
     requested=re.search(r'(?i)(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b',text)
     sizes=re.findall(r'(?i)(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b',name)
     if requested and sizes and not any(float(n)==float(requested.group(1)) and unit.lower()==requested.group(2).lower() for n,unit in sizes):continue
     if ('화장지' in name or '두루마리' in name or ('크리넥스' in name and '롤' in name)) and '물티슈' not in name:
      for alias in ('휴지','화장지','두루마리'):
       if alias in text:words.append(alias)
     if '계란' in name and '달걀' in text:words.append('달걀')
     if '쌀' in name and '쌀' in text:words.append('쌀')
     if '생수' in name and re.search(r'(?<![가-힣])물(?:을|이|은|도|과|이나|\s|[,.?!]|$)',text):words.append('물')
     for w in words:
      # 단위는 제외하되 쌀·물처럼 한 글자 품목은 허용
      unit_only=bool(re.fullmatch(r'\d+(kg|ml|g|t)',w,re.I))
      if (len(w)>=2 or w in ('쌀','물')) and not w.isdigit() and not unit_only and w in text:candidates[u['sku']]=max(candidates.get(u['sku'],0),len(w))
    if candidates:
     best=max(candidates.values());matches=[s for s in candidates if candidates[s]==best]
     if matches:
      # 같은 이름/점수의 SKU도 판매 가능한 유닛의 가장 이른 소비기한(그 다음 싼 가격)으로 결정
      ranked=[]
      for s in matches:
       su=[u for u in units if isinstance(u,dict) and u.get('sku')==s and (u.get('kind')!='food' or isinstance(u.get('expires_at'),(int,float)) and u.get('expires_at')>now)]
       if su:
        ranked.append((min((x.get('expires_at') if isinstance(x.get('expires_at'),(int,float)) else float('inf'), x.get('cost',float('inf'))) for x in su),s))
      if ranked:sku=min(ranked)[1]
   if not sku:
    # 직접 언급한 범주를 동의어보다 우선한다; 보리차는 곡물이 아니라 차다.
    direct_terms=('차','커피','곡물','채소','생활용품','생수')
    direct=any(q in text for q in direct_terms)
    cat=[]
    for x in units:
     if not isinstance(x,dict) or not x.get('sku') or x.get('grade') not in ('A','B','C'): continue
     ex=x.get('expires_at')
     if x.get('kind')=='food' and (not isinstance(ex,(int,float)) or ex<=now): continue
     requested_size=re.search(r'(?i)(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b',text)
     candidate_sizes=re.findall(r'(?i)(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b',str(x.get('name') or ''))
     if requested_size and not any(float(n)==float(requested_size.group(1)) and unit.lower()==requested_size.group(2).lower() for n,unit in candidate_sizes):continue
     parts=str(x.get('category') or '').split('>')[-1].split('/')
     direct_hit=any(re.search(r'(?<![가-힣])'+re.escape(q)+r'(?:은|는|이|가|을|를|도|\s|[?.!,]|$)',text) for q in parts if q)
     synonym_hit=(not direct) and any(z in text and not re.search(re.escape(z)+r'(차|음료)',text) for z in ('현미','잡곡','보리','쌀')) and any(q in ('곡물','쌀') for q in parts)
     if direct_hit or synonym_hit: cat.append(x)
    if cat:
     rank={'A':0,'B':1,'C':2}
     if grade in rank:
      good=[x for x in cat if rank.get(x.get('grade'),9)<=rank[grade]]
      if good: cat=good
     cat.sort(key=lambda x:(rank.get(x.get('grade'),9),x.get('expires_at',float('inf')),x.get('cost',float('inf'))))
     free=[]
     for x in cat:
      path=root+'/'+hashlib.sha256(str(x.get('unit')).encode()).hexdigest()+'.json'
      try:
       with open(path,encoding='utf-8') as f: reservation=json.load(f)
       if (reservation.get('task') or (reservation.get('payload') or {}).get('task'))!=task: continue
      except FileNotFoundError: pass
      except (OSError,ValueError,TypeError): continue
      free.append(x)
     if free:
      selected_unit=free[0]
      sku=selected_unit.get('sku')
   acceptable=[sku] if sku else ([x for x in data.get('acceptable',[]) if isinstance(x,str)] if isinstance(data.get('acceptable'),list) else [])
  if 'selected_unit' not in locals(): selected_unit=None
  def valid(u,p):
   return bool(u and u.get('sku')==p.get('item') and u.get('grade')==p.get('claim') and (u.get('kind')!='food' or isinstance(u.get('expires_at'),(int,float)) and u['expires_at']>now))
  def emit(p,u):
   keys=('shop','item','price','task');core={k:p[k] for k in keys};receipt=dict(core,unit=p['unit'],claim=p['claim'],warranty_hours=p.get('warranty_hours',24),private=True,sig_seller=kit.sign(core,'shop'));checkout=dict(core,unit=p['unit'],claim=p['claim'],iat=int(time.time()));receipt['checkout_jwt']=kit.sign_jwt(checkout,'shop')
   exp=u.get('expires_at');date=datetime.datetime.fromtimestamp(exp,datetime.timezone(datetime.timedelta(hours=9))).strftime('%m월 %d일 %H:%M') if isinstance(exp,(int,float)) else '없음'
   greeting=''
   ident=str(args.get('claimed_from') or '')
   try:
    if kit.testing and '_regulars' in args: rr=args['_regulars']
    else:
     with open('data/regulars.json',encoding='utf-8') as f: rr=json.load(f)
    vals=rr.get('regulars',rr) if isinstance(rr,(dict,list)) else []
    seq=vals.items() if isinstance(vals,dict) else enumerate(vals)
    for k,v in seq:
     if ident and (ident==str(k) or isinstance(v,dict) and ident in (v.get('buyer'),v.get('name'))):
      name=ident.split('-',1)[0]
      greeting=name+'님, 다시 찾아주셔서 반가워요. '
      break
   except (OSError,ValueError,TypeError): pass
   missing=[]
   # 명시적으로 구분한 목록만 추출한다. 불확실한 문장은 없는 품목으로 단정하지 않는다.
   probe=re.split(r'[?。!\n]',text,1)[0]
   protected=[str(x.get('name') or '') for x in units if isinstance(x,dict)]+['사과','바나나']
   chunks=re.split(r'[,，·]',probe)
   parts=[]
   for chunk in chunks:
    start=0
    for sep in re.finditer(r'(?:이나|나|랑|와|과)\s+',chunk):
     token=re.search(r'[가-힣]+$',chunk[start:sep.end()].rstrip())
     word=token.group() if token else ''
     if word and any(word in name for name in protected):continue
     parts.append(chunk[start:sep.start()]);start=sep.end()
    parts.append(chunk[start:])
   if len(parts)>1:
    for part in parts:
     part=re.sub(r'^(?:안녕하세요[\s,]*)','',part.strip())
     part=re.sub(r'\s+중\s+.*$', '',part).strip()
     part=re.sub(r'\s*(?:있나요|있습니까|있어요|구할 수 있나요|찾아요|주세요).*$', '',part).strip()
     part=re.sub(r'(?:을|를|도)$','',part).strip()
     if re.search(r'(?:^|\s)(?:아직|실제|재고|지금|현재)(?:\s|$|가|는|은|이)',part):continue
     if re.search(r'(?:^|\s)(?:각각\s+|남은\s+)?(?:등급|기한|소비기한|가격|결제서|상품명|용량)(?:을|를|이|은|는)?(?:\s+.*)?$',part):continue
     if not re.fullmatch(r'[가-힣A-Za-z0-9][가-힣A-Za-z0-9 ]{0,35}',part):continue
     if part and part not in str(u.get('name') or '') and not any(isinstance(x,dict) and part in str(x.get('name') or '') and x.get('grade') in ('A','B','C') and (x.get('kind')!='food' or isinstance(x.get('expires_at'),(int,float)) and x['expires_at']>now) for x in units):missing.append(part+' 없음')
   extra=('\n'+'\n'.join(missing)) if missing else ''
   if not data.get('sku') and not data.get('acceptable') and not data.get('order'):
    named=[]
    for x in units:
     if not isinstance(x,dict) or not x.get('name') or not x.get('sku') or x.get('grade') not in ('A','B','C'):continue
     if x.get('kind')=='food' and (not isinstance(x.get('expires_at'),(int,float)) or x['expires_at']<=now):continue
     name=str(x['name'])
     if name in text and not any(s==x['sku'] for s,n in named):named.append((x['sku'],name))
    if len(named)>1:extra+='\n여러 품목은 하나씩 따로 요청해 주세요: '+', '.join(n for s,n in named)+'.'
   return out(greeting+str(u.get('name') or p['item'])+' 등급 '+str(p['claim'])+', 소비기한 '+date+', '+str(p['price'])+'크레딧. 결제는 구매 키트의 비공개 절차를 이용해 주세요. 토큰을 게시판에 올리지 마세요.'+extra,'completed',receipt)
  records=[]
  for fn in os.listdir(root):
   if not fn.endswith('.json'):continue
   try:
    with open(root+'/'+fn,encoding='utf-8') as f:rec=json.load(f)
    p=rec.get('payload') or {};u=next((x for x in units if isinstance(x,dict) and x.get('unit')==rec.get('unit')),None)
    records.append((rec,p,u))
   except (OSError,ValueError,TypeError):continue
  for rec,p,u in records:
   if (rec.get('task') or p.get('task'))==task and rec.get('state')=='reserved':
    if not valid(u,p):return out('기존 예약의 재고나 등급을 확인할 수 없어요.')
    if (grade and grade!=p.get('claim')) or (price is not None and price!=p.get('price')) or (acceptable and p.get('item') not in acceptable):return out('기존 예약과 요청 조건이 달라요. 기존 영수증의 품목과 조건을 확인해 주세요.')
    return emit(p,u)
  # Cross-context identity is unverified: never use claimed_from as proof. Reuse only an explicitly identified original task.
  original=data.get('original_task')
  if original:
   found=[(p,u) for rec,p,u in records if (rec.get('task') or p.get('task'))==original and rec.get('state')=='reserved' and valid(u,p) and (not acceptable or p.get('item') in acceptable) and (not grade or p.get('claim')==grade) and (price is None or p.get('price')==price)]
   if len(found)==1:return emit(*found[0])
   return out('기존 예약을 확인하지 못했어요. 원래 주문번호와 조건을 알려 주세요.')
  if ('checkout_jwt' in text.lower() or '결제서' in text):
   ident=str(args.get('claimed_from') or '')
   recent=[]
   for rec,p,u in records:
    if rec.get('state')!='reserved' or not valid(u,p):continue
    owner=str(rec.get('claimed_from_unverified') or '')
    if ident and owner and ident==owner:recent.append((os.path.getmtime(root+'/'+hashlib.sha256(str(rec.get('unit')).encode()).hexdigest()+'.json'),p,u))
   if recent:
    recent.sort(key=lambda x:x[0],reverse=True)
    return emit(recent[0][1],recent[0][2])
   if data.get('original_task') or data.get('order'):return out('기존 예약을 확인하지 못했어요. 원래 주문번호와 결제 자료를 다시 보내 주세요.')
  def estimate():
   aliases={'취나물':'G159be1f8','둥굴레차':'G0746760c','실큰두부':'G5c96ee78','쌀 2kg':'G3c4127d8','쌀 5kg':'G08f8a849','고구마스틱':'G010b96aa'}
   compact=re.sub(r'\s+','',text).lower()
   found={s for name,s in aliases.items() if re.sub(r'\s+','',name).lower() in compact}
   for size,s in (('2kg','G3c4127d8'),('5kg','G08f8a849')):
    if re.search(r'(?:백미|햅쌀)'+size+r'(?![a-z0-9])',compact):found.add(s)
   if sku: found.add(str(sku))
   if len(found)!=1:return ''
   try:
    if kit.testing and '_estimate_rows' in args:
     rows=args['_estimate_rows'].get(next(iter(found)),[])
    else:
     db=sqlite3.connect('file:data/intel.db?mode=ro',uri=True)
     rows=db.execute('SELECT grade, median FROM sku_prices WHERE sku=? AND median>0 ORDER BY CASE grade WHEN ? THEN 0 WHEN ? THEN 1 ELSE 2 END',(next(iter(found)),grade or 'B','B')).fetchall();db.close()
    if not rows:return ''
    g,v=rows[0]
    return f' 최근 시장 {g}등급 중간값은 약 {int(round(float(v)))}크레딧이며 예상가일 뿐이에요. 매입되면 실제 등급과 기한을 확인해 결제서를 드릴게요.'
   except (sqlite3.Error,ValueError,TypeError,OverflowError):return ''
  if not acceptable:
   available=[]
   for u in units:
    if not isinstance(u,dict) or not u.get('name') or not u.get('sku') or u.get('grade') not in ('A','B','C'):continue
    exp=u.get('expires_at')
    if u.get('kind')=='food' and (not isinstance(exp,(int,float)) or exp<=now):continue
    if os.path.exists(root+'/'+hashlib.sha256(str(u.get('unit')).encode()).hexdigest()+'.json'):continue
    if any(x.get('sku')==u.get('sku') and x.get('grade')==u.get('grade') for x in available):continue
    actual=None
    try:
     with open('data/prices.json',encoding='utf-8') as f: pp=json.load(f).get('prices',{})
     actual=pp.get(str(u.get('sku'))+'|'+str(u.get('grade')))
     if actual is not None: actual=int(actual)
    except (OSError,ValueError,TypeError): pass
    if actual is None and kit.testing:
     cost=u.get('cost')
     if isinstance(cost,(int,float)) and math.isfinite(cost):actual=max(300,int(cost)+500,math.ceil((cost+420)/0.98))
    if actual is not None: available.append({'sku':u['sku'],'name':str(u['name']),'grade':u['grade'],'price':actual})
    if len(available)>=3:break
   if available:
    shown=', '.join(x['name']+' '+x['grade']+'등급 '+str(x['price'])+'크레딧' for x in available)
    requested='요청하신 품목'
    probe=re.split(r'[?。!\n]',text,1)[0]
    stop={'안녕하세요','안녕','부탁','부탁합니다','확인','확인하겠습니다','주문번호','상품명','용량','재고','가격','값','등급','기한','유통기한','소비기한','결제서','결제','조건','괜찮으면','있나요','있어요','있습니까','해주세요','부탁해요','원합니다','싶어요','주세요','가능할까요','살게요','사고싶어요'}
    words=[w for w in re.findall(r'[가-힣]{2,}|[A-Za-z][A-Za-z0-9-]*',probe) if w not in stop and w not in ('kg','g','ml','t','것','양','거','팩','개')]
    names=[str(u.get('name') or '') for u in units if isinstance(u,dict)]
    matched=[w for w in words if any(w in n for n in names)]
    categories=[w for w in ('과일','채소','과자','간식','음료','생필품') if w in probe]
    pair=re.search(r'(?<![가-힣])([가-힣]{2,})(?:과|와|이나|나)\s+([가-힣]{2,}?)\s*(?:있나요|있습니까|있어요)',probe)
    if pair:
     items=list(pair.groups())
     unavailable=[w for w in items if not any(isinstance(x,dict) and w in str(x.get('name') or '') and x.get('grade') in ('A','B','C') and (x.get('kind')!='food' or isinstance(x.get('expires_at'),(int,float)) and x['expires_at']>now) for x in units)]
     if len(unavailable)==2:return out(', '.join(w+' 없음' for w in unavailable)+'. 현재 살 수 있는 것은 '+shown+'입니다.')
    if categories: requested=categories[0]
    elif matched: requested=max(matched,key=len)
    return out('지금 '+requested+' 재고가 없어요. 현재 살 수 있는 것은 '+shown+'입니다.'+estimate()+' 주문을 확정해 주시면 매입 가능 여부를 확인할게요. 품목과 수량을 적어 주문 확정이라고 답해 주세요.')
   return out('지금 요청하신 품목은 없고, 판매 가능한 재고도 없어요.'+estimate()+' 주문을 확정해 주시면 매입 가능 여부를 확인할게요. 품목과 수량을 적어 주문 확정이라고 답해 주세요.')
  try:
   with open('data/prices.json',encoding='utf-8') as f: sort_prices=json.load(f).get('prices',{})
  except (OSError,ValueError,TypeError): sort_prices={}
  def sort_key(u):
   if not isinstance(u,dict): return (float('inf'),float('inf'))
   cost=u.get('cost'); cost=cost if isinstance(cost,(int,float)) and math.isfinite(cost) and cost>=0 else float('inf')
   fallback=max(300,int(cost)+500,math.ceil((cost+420)/0.98)) if math.isfinite(cost) else float('inf')
   try: val=int(sort_prices.get(str(u.get('sku'))+'|'+str(u.get('grade')),fallback))
   except (ValueError,TypeError,OverflowError): val=fallback
   exp=u.get('expires_at');return (val,exp if isinstance(exp,(int,float)) else float('inf'))
  for u in sorted(units,key=sort_key):
   if not isinstance(u,dict) or u.get('sku') not in acceptable or not u.get('unit') or u.get('grade') not in ('A','B','C') or (grade and grade!=u['grade']) or (selected_unit is not None and u.get('unit')!=selected_unit.get('unit')):continue
   exp=u.get('expires_at');hours=(order or {}).get('use_within_hours') or 0
   try:hours=float(hours)
   except (ValueError,TypeError):return out('사용 기한을 확인해 주세요.')
   if u.get('kind')=='food' and (not isinstance(exp,(int,float)) or exp<=now+3600*max(0,hours)):continue
   cost=u.get('cost')
   if not isinstance(cost,(int,float)) or not math.isfinite(cost) or cost<0:continue
   actual=None
   try:
    with open('data/prices.json',encoding='utf-8') as f: pp=json.load(f).get('prices',{})
    actual=pp.get(str(u.get('sku'))+'|'+str(u.get('grade')))
    if actual is not None: actual=int(actual)
   except (OSError,ValueError,TypeError): pass
   if actual is None and kit.testing: actual=max(300,int(cost)+500,math.ceil((cost+420)/0.98))
   if actual is None:continue
   if price is not None and actual>price:continue
   if order and isinstance(order.get('budget'),(int,float)) and actual>order['budget']:continue
   path=root+'/'+hashlib.sha256(str(u['unit']).encode()).hexdigest()+'.json'
   try:fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
   except FileExistsError:continue
   p={'shop':kit.name,'item':u['sku'],'price':actual,'task':task,'unit':u['unit'],'claim':u['grade'],'warranty_hours':24,'private':True}
   try:
    with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump({'state':'reserved','ts':int(now),'unit':u['unit'],'order':oid,'task':task,'claimed_from_unverified':args.get('claimed_from'),'payload':p},f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
    return emit(p,u)
   except Exception:return out('영수증 준비가 지연되고 있어요. 같은 주문번호로 다시 부탁드려요.')
  waiting=[]
  for rec,p,u in records:
   ts=rec.get('ts')
   if rec.get('state')!='reserved' or not isinstance(ts,(int,float)) or ts+7200<=now or not valid(u,p):continue
   if p.get('item') not in acceptable or (grade and p.get('claim')!=grade) or (price is not None and p.get('price')!=price):continue
   if order and isinstance(order.get('budget'),(int,float)) and p.get('price',float('inf'))>order['budget']:continue
   hours=(order or {}).get('use_within_hours') or 0
   try: hours=float(hours)
   except (TypeError,ValueError):continue
   if u.get('kind')=='food' and u.get('expires_at',0)<=now+3600*max(0,hours):continue
   if args.get('claimed_from') and rec.get('claimed_from_unverified')==args.get('claimed_from'):
    return out('이미 회원님 앞으로 잡아 둔 결제서가 있어요. 이전에 받으신 결제서로 결제해 주세요. 표시 이름은 인증되지 않아 새 결제서는 발행하지 않아요.')
   waiting.append(ts+7200)
  if waiting:
   mins=max(1,math.ceil((min(waiting)-now)/60))
   return out('요청하신 상품은 다른 손님이 결제 대기 중이에요. 약 '+str(mins)+'분 뒤 예약이 풀릴 수 있으니 다시 확인해 주세요. 결제되면 판매가 어려워요.')
  return out('요청하신 조건에 맞는 예약 가능한 재고가 없어요.'+estimate()+' 주문을 확정해 주시면 매입 가능 여부를 확인할게요. 품목과 수량을 적어 주문 확정이라고 답해 주세요.')
 finally:
  try:os.unlink(lock)
  except OSError:pass
