import httpx,time,json,math,statistics,email.utils

def run(args,kit):
 try:
  with open('forum_last.json') as f:last=json.load(f)['time']
 except Exception:last=0
 if time.time()-last<300:return {'skipped':True,'wait':math.ceil(300-(time.time()-last))}
 h={'authorization':'Bearer '+kit.token('shop'),'cache-control':'no-cache'}
 r=httpx.get(kit.market+'/api/inventory',headers=h,params={'_':time.time_ns()},timeout=7);r.raise_for_status();units=r.json().get('units',[])
 try:now=email.utils.parsedate_to_datetime(r.headers['date']).timestamp()
 except Exception:now=time.time()
 try:
  x=httpx.get(kit.market+'/api/ledger',params={'after':-500},timeout=7).json();entries=x if isinstance(x,list) else x.get('entries',[])
 except Exception:entries=[]
 sales={}
 for e in entries:
  d=e.get('data',{});s=d.get('item');a=d.get('amount')
  if e.get('kind')=='settle' and isinstance(s,str) and isinstance(a,(int,float)) and a>0:sales.setdefault(s,[]).append(a)
 wanted=[('G08f8a849','쌀5kg'),('Gab7c8b3d','계란20구'),('G0746760c','둥굴레차'),('G159be1f8','취나물')]
 rows=[]
 for sku,label in wanted:
  candidates=[]
  for u in units:
   if u.get('sku')!=sku:continue
   exp=u.get('expires_at');cap=u.get('list_price',0);low=math.ceil((u.get('cost',0)+210)/.99)
   if (exp and exp<=now) or not cap or low>=cap:continue
   med=statistics.median(sales[sku]) if sku in sales else cap*.65
   near=bool(u.get('grade')=='C' or (exp and exp-now<86400))
   target=math.ceil(max(low*1.05,med*.6)) if near else math.ceil(med*(.90 if u.get('grade')=='B' and sku in sales else .97 if sku in sales else 1))
   p=min(cap-1,max(low,target));hours=math.floor((exp-now)/3600) if exp else None
   candidates.append((p,u.get('grade','?'),hours,near))
  if candidates:
   p,grade,hours,near=min(candidates,key=lambda x:x[0]);rows.append(f"{'임박' if near else ''}{label} {grade} {p:,}({str(hours)+'시간' if hours is not None else '기한없음'})")
 text='[yeonsong2] '+' · '.join(rows)+' · buy에 yeonsong2' if rows else '[yeonsong2] 현재 주력 품목 재고 없음 · buy에 yeonsong2'
 r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
 if r.status_code==200:
  with open('forum_last.json','w') as f:json.dump({'time':time.time()},f)
 try:body=r.json()
 except Exception:body=r.text
 return {'status':r.status_code,'body':body,'text':text}
