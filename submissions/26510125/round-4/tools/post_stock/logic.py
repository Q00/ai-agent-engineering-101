import httpx,time,json,math,statistics,email.utils

def run(args,kit):
 try:
  with open('forum_last.json') as f:last=json.load(f)['time']
 except Exception:last=0
 if time.time()-last<300:return {'skipped':True,'wait':math.ceil(300-(time.time()-last))}
 h={'authorization':'Bearer '+kit.token('shop'),'cache-control':'no-cache'}
 r=httpx.get(kit.market+'/api/inventory',headers=h,params={'_':time.time_ns()},timeout=7);r.raise_for_status()
 try:now=int(email.utils.parsedate_to_datetime(r.headers['date']).timestamp())
 except Exception:now=time.time()
 units=r.json().get('units',[])
 x=httpx.get(kit.market+'/api/ledger',params={'after':-500,'_':time.time_ns()},timeout=7).json();entries=x if isinstance(x,list) else x.get('entries',[])
 sales={}
 for e in entries:
  d=e.get('data',{});s=d.get('sku') or d.get('item');g=d.get('grade');p=d.get('amount')
  if e.get('kind')=='settle' and s and g and isinstance(p,(int,float)) and p>0:sales.setdefault((s,g),[]).append(p)
 best={}
 for u in units:
  exp=u.get('expires_at');s=u.get('sku');g=u.get('grade');cap=int(u.get('list_price') or 0);vals=sales.get((s,g),[])
  if not s or not vals or cap<=0 or (exp and exp<=now):continue
  med=statistics.median(vals);low=math.ceil(int(u.get('cost') or 0)/.964);p=math.ceil(med*1.05)
  if s=='G08f8a849':p=max(p,16500)
  if g!='C' and u.get('supplied_at') and 172800-(now-int(u['supplied_at']))%172800<=21600:p=math.ceil(med*.95)
  if med*.97>=low:p=max(p,low)
  if med*.97>=low and cap<low:continue
  p=min(cap,p);key=(p,exp or float('inf'))
  if s not in best or key<best[s][0]:best[s]=(key,u,p)
 wanted=[('G08f8a849','쌀5kg'),('Gab7c8b3d','계란20구'),('G0746760c','둥굴레차'),('G159be1f8','취나물')]
 rows=[]
 for sku,label in wanted:
  if sku not in best:continue
  _,u,p=best[sku];exp=u.get('expires_at');hours=str(max(0,math.floor((exp-now)/3600)))+'시간' if exp else '기한없음';near=u.get('grade')=='C' or (exp and exp-now<86400)
  rows.append(f"{label} {u.get('grade')} {p:,}({hours})"+(' 임박 할인' if near else ''))
 text='[yeonsong2] '+' · '.join(rows)+' · buy에 yeonsong2' if rows else '[yeonsong2] 현재 주력 품목 재고 없음 · buy에 yeonsong2'
 r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
 if r.status_code==200:
  with open('forum_last.json','w') as f:json.dump({'time':time.time()},f)
 try:body=r.json()
 except Exception:body=r.text
 return {'status':r.status_code,'body':body,'text':text}