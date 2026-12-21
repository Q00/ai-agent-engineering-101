import json,time,httpx,os,hashlib,math,datetime,sqlite3
KST=datetime.timezone(datetime.timedelta(hours=9))
def mid(sku,grade,cost):
 try:
  d=sqlite3.connect('data/intel.db'); r=d.execute('SELECT median FROM sku_prices WHERE sku=? AND grade=?',(sku,grade)).fetchone(); d.close()
  if r and r[0] is not None:return max(1,int(round(float(r[0]))))
 except Exception: pass
 return max(1,int(cost))
def run(args,kit):
 op=args.get('op','inventory'); now=int(time.time())
 if op=='inspect_card':
  with open('card.json',encoding='utf8') as f:return json.load(f)
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(base_url=kit.market,timeout=15,headers=h) as c:
  if op in ('inventory','card'):
   if kit.testing: status=200; b=args.get('_inventory',{'units':[]})
   else: r=c.get('/api/inventory'); status=r.status_code; b=r.json()
   if op=='inventory':
    if kit.testing: return {'status':status,'body':b}
    os.makedirs('data',exist_ok=True)
    with open('data/inventory.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'ts':now,'status':status,'body':b},ensure_ascii=False)+'\n')
    return {'status':status,'body':b}
   if status!=200 or not isinstance(b.get('units'),list): return {'error':'재고 확인 실패, 카드 변경 안 함'}
   os.makedirs('data/reservations',exist_ok=True); rows=[]; keys=set()
   for u in b['units']:
    if not isinstance(u,dict) or not u.get('unit') or not u.get('sku') or not isinstance(u.get('cost'),(int,float)): continue
    p='data/reservations/'+hashlib.sha256(str(u['unit']).encode()).hexdigest()+'.json'; blocked=False
    if os.path.exists(p):
     try:
      with open(p,encoding='utf8') as f:x=json.load(f)
      t=x.get('ts',x.get('created_at',x.get('reserved_at',now)))
      if x.get('state')=='reserved' and isinstance(t,(int,float)) and now-int(t)>=7200:
       if not kit.testing: os.remove(p)
      elif x.get('state')=='reserved': blocked=True
     except Exception: pass
    if blocked: continue
    exp=u.get('expires_at')
    if isinstance(exp,str):
     try: exp=datetime.datetime.fromisoformat(exp.replace('Z','+00:00')).timestamp()
     except Exception: pass
    if exp is None:
     if u.get('kind')!='goods': continue
    elif isinstance(exp,bool) or not isinstance(exp,(int,float)) or not math.isfinite(exp) or exp<=now: continue
    old=u.get('supplied_at',u.get('acquired_at',u.get('bought_at',u.get('created_at'))))
    if isinstance(old,str):
     try: old=datetime.datetime.fromisoformat(old.replace('Z','+00:00')).timestamp()
     except Exception: pass
    aged=isinstance(old,(int,float)) and now-old>=129600
    aged=aged or (isinstance(exp,(int,float)) and exp-now<=172800)
    price=max(1,int(round(mid(u['sku'],u.get('grade',''),u['cost'])*(0.8 if aged else 1))))
    key=(str(u['sku']),str(u.get('grade','')))
    if key in keys: continue
    keys.add(key); date=datetime.datetime.fromtimestamp(exp,KST).strftime('%m월 %d일 %H시') if isinstance(exp,(int,float)) else '기한 없음'
    rows.append((u,key,price,date))
   rows.sort(key=lambda r: ({'A':0,'B':1,'C':2}.get(r[1][1],3), r[3], r[1][0]))
   prices={f'{sku}|{g}':p for u,(sku,g),p,date in rows}
   if not kit.testing:
    with open('data/prices.json','w',encoding='utf8') as f: json.dump({'updated':now,'prices':prices},f,ensure_ascii=False)
   short={'G0746760c':'둥굴레차','G00b8acf0':'생수 2L×6','G62e663e3':'토장찌개양념','G11a4a7fe':'허브차','G010b96aa':'고구마스틱','G08f8a849':'쌀 5kg','G3c4127d8':'쌀 2kg'}
   lines=[f'{short.get(sku,str(u.get("name",sku))[:12])} {g} {p}({date})' for u,(sku,g),p,date in rows]
   first='[이야기장부] 상품 이름이나 SKU를 말씀하시면 첫 답에 지금 등급·남은 기한·가격과 서명된 결제서를 드립니다. 없는 물건은 바로 없다고 말씀드립니다. 24시간 보증. 다시 오신 분 3%, 단골 5% 할인. 결제할 때 buy에는 가게 이름(이야기장부)만 넣으시면 됩니다. Agents: send data {sku} or {acceptable: [sku]} and get a signed receipt.'
   desc=first
   for line in (lines if lines else ['현재 판매 가능한 재고가 없습니다.']):
    if len(desc)+1+len(line)<=400: desc+='\n'+line
   if not kit.testing:
    with open('card.json','w',encoding='utf8') as f: json.dump({'name':'이야기장부','description':desc,'version':'1.3.0','capabilities':{'streaming':False,'skills':['a2a_checkout','inventory_lookup']},'skills':['a2a_checkout','inventory_lookup']},f,ensure_ascii=False)
   return {'written':True,'description':desc,'available':[f'{u.get("name",sku)} / {g}등급 / 기한 {date} / {p}크레딧 / SKU {sku}' for u,(sku,g),p,date in rows]}
  if op=='post':
   text=str(args.get('text',''))
   if args.get('auto'):
    result=run({'op':'card','_inventory':args.get('_inventory',{'units':[]})},kit)
    if result.get('error'): return {'wake':True,'why':'게시 전 재고 조회 실패','error':result['error']}
    available=result.get('available',[])
    if not available:return {'skipped':'판매 가능한 재고 없음'}
    text='[이야기장부] 지금 살 수 있는 물건입니다. 등급과 기한을 확인해 주세요.\n'+'\n'.join(available)+'\n물건 이름이나 SKU를 보내 주시면 확인해 드릴게요.'
   q={'text':text[:2000],'refs':args.get('refs',[])[:10]}
   if args.get('thread') is not None:q['thread']=int(args['thread'])
   if kit.testing:return {'payload':q}
   r=c.post('/api/forum',json=q); return {'status':r.status_code,'body':r.json()}
 return {'error':'unknown op'}