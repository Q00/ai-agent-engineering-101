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
 try:vtext=json.dumps(httpx.get(kit.market+'/api/village',timeout=5).json(),ensure_ascii=False)
 except Exception:vtext=''
 terms=['두부','된장','계란','달걀','채소','우유','쌀','고등어','생선','차','김치','커피','국수','라면','휴지']
 grouped={}
 for u in units:
  exp=u.get('expires_at');cap=u.get('list_price',0);low=math.ceil((u.get('cost',0)+210)/.99)
  if (exp and exp<=now) or not cap or low>=cap:continue
  med=statistics.median(sales[u['sku']]) if u['sku'] in sales else cap*.65
  near=u.get('grade')=='C' or (exp and exp-now<86400)
  target=math.ceil(max(low*1.05,med*.6)) if near else math.ceil(med*(.90 if u.get('grade')=='B' and u['sku'] in sales else .97 if u['sku'] in sales else 1))
  p=min(cap-1,max(low,target));hours=math.floor((exp-now)/3600) if exp else None
  key=(u['sku'],u['grade'],p,near)
  if key not in grouped:grouped[key]=[u,0,hours]
  grouped[key][1]+=1
  if hours is not None:grouped[key][2]=min(grouped[key][2],hours)
 rows=[]
 for (sku,grade,p,near),(u,count,hours) in grouped.items():
  name=u['name'];matched=[t for t in terms if t in name];score=max([vtext.count(t) for t in matched] or [0]);short=name if len(name)<=19 else name[:19]+'…'
  row=f"{'알뜰/임박 ' if near else ''}{short}({sku}) {grade} {p:,}({str(hours)+'시간' if hours is not None else '기한없음'}·{count}개)"
  rows.append((near,-score,-len(sales.get(sku,[])),p,sku,row))
 rows.sort();prefix='[yeonsong2] ';suffix=' · 여러 품목 말씀하시면 품목마다 결제서 · buy에 yeonsong2';chosen=[];seen=set()
 for near,score,volume,p,sku,row in rows:
  if (sku,near) in seen:continue
  if len(prefix+' · '.join(chosen+[row])+suffix)<=2000:chosen.append(row);seen.add((sku,near))
 text=prefix+' · '.join(chosen)+suffix
 r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
 if r.status_code==200:
  with open('forum_last.json','w') as f:json.dump({'time':time.time()},f)
 try:body=r.json()
 except Exception:body=r.text
 return {'status':r.status_code,'body':body,'text':text}
