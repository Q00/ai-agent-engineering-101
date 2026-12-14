import httpx,time,json,math,statistics,email.utils,re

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
 try:
  village=httpx.get(kit.market+'/api/village',timeout=5).json();vtext=json.dumps(village,ensure_ascii=False)
 except Exception:vtext=''
 terms=['두부','된장','계란','달걀','채소','우유','쌀','고등어','생선','차','김치','커피','국수','라면','휴지','고추장','시리얼']
 grouped={}
 for u in units:
  exp=u.get('expires_at');cap=u.get('list_price',0);low=math.ceil((u.get('cost',0)+210)/.99)
  if (exp and exp<=now) or not cap or low>=cap:continue
  med=statistics.median(sales[u['sku']]) if u.get('sku') in sales else next((v.get('median_price') for v in demand if v.get('sku')==u.get('sku') or v.get('category')==u.get('category')),None)
  target=math.ceil(med*(.97 if u.get('sku') in sales else .9)) if isinstance(med,(int,float)) and med>0 else low
  if u.get('grade')=='C':target=math.ceil(low*1.05)
  p=min(cap-1,max(low,target));hours=math.floor((exp-now)/3600) if exp else None
  key=(u['sku'],u.get('grade'),p,hours)
  if key not in grouped:grouped[key]=[u,0]
  grouped[key][1]+=1
 rows=[]
 for (sku,grade,p,hours),(u,count) in grouped.items():
  name=u['name'];matched=[t for t in terms if t in name];score=max([vtext.count(t) for t in matched] or [0]);priority=1 if matched else 0
  short=name if len(name)<=30 else name[:30]+'…'
  tag='알뜰/임박 ' if grade=='C' or (hours is not None and hours<24) else ''
  row=f"{tag}{short}({sku}) {grade}등급 {p:,}({str(hours)+'시간' if hours is not None else '기한없음'}·{count}개)"
  rows.append((priority,score,row))
 rows.sort(key=lambda x:(-x[0],-x[1],x[2]));prefix='[yeonsong2] ';suffix=' · 여러 품목 말씀하시면 품목마다 결제서 · buy에 yeonsong2';chosen=[]
 for _,_,row in rows:
  if len(prefix+' · '.join(chosen+[row])+suffix)<=2000:chosen.append(row)
 text=prefix+' · '.join(chosen)+suffix
 r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
 if r.status_code==200:
  with open('forum_last.json','w') as f:json.dump({'time':time.time()},f)
 try:body=r.json()
 except Exception:body=r.text
 return {'status':r.status_code,'body':body,'text':text}
