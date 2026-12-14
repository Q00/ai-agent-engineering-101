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
  x=httpx.get(kit.market+'/api/ledger',params={'after':-500,'_':time.time_ns()},timeout=7).json();entries=x if isinstance(x,list) else x.get('entries',[])
 except Exception:entries=[]
 sales={}
 for e in entries:
  d=e.get('data',{});s=d.get('item');a=d.get('amount')
  if e.get('kind')=='settle' and isinstance(s,str) and isinstance(a,(int,float)) and a>0:sales.setdefault(s,[]).append(a)
 try:
  d=httpx.get(kit.market+'/api/demand',headers=h,params={'_':time.time_ns()},timeout=5).json();demand=d if isinstance(d,list) else d.get('demand',[])
 except Exception:demand=[]
 rows=[]
 for u in units:
  exp=u.get('expires_at');cap=u.get('list_price',0);low=math.ceil((u.get('cost',0)+210)/.99)
  if (exp and exp<=now) or not cap or low>=cap:continue
  med=statistics.median(sales[u['sku']]) if u.get('sku') in sales else next ( (v.get('median_price') for v in demand if v.get('sku')==u.get('sku') or v.get('category')==u.get('category')),None)
  target=math.ceil(med*(.97 if u.get('sku') in sales else .9)) if isinstance(med,(int,float)) and med>0 else low
  if u.get('grade')=='C':target=math.ceil(low*1.05)
  price=min(cap-1,max(low,target));hours=math.floor((exp-now)/3600) if exp else None
  tag='알뜰/임박 ' if u.get('grade')=='C' or (hours is not None and hours<24) else ''
  row=f"{tag}{u['name']}({u['sku']}) {u['grade']}등급 {price:,}({str(hours)+'시간' if hours is not None else '기한없음'}·1개)"
  rows.append(row)
 text='[yeonsong2] '+' · '.join(rows)+' · 여러 품목 말씀하시면 품목마다 결제서 · buy에 yeonsong2'
 if len(text)>2000:
  prefix='[yeonsong2] ';suffix=' · 여러 품목 말씀하시면 품목마다 결제서 · buy에 yeonsong2';chosen=[]
  for row in rows:
   if len(prefix+' · '.join(chosen+[row])+suffix)<=2000:chosen.append(row)
  text=prefix+' · '.join(chosen)+suffix
 r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
 if r.status_code==200:
  with open('forum_last.json','w') as f:json.dump({'time':time.time()},f)
 try:body=r.json()
 except Exception:body=r.text
 return {'status':r.status_code,'body':body,'text':text}
