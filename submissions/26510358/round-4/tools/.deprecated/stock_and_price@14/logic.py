import email.utils,json,math,os,statistics,time
from collections import defaultdict
from datetime import datetime,timezone,timedelta
from pathlib import Path
import httpx

def load(p,default):
 try:return json.loads(Path(p).read_text(encoding='utf8'))
 except FileNotFoundError:return default

def save(p,obj):
 p.parent.mkdir(parents=True,exist_ok=True)
 q=str(p)+'.next';Path(q).write_text(json.dumps(obj,ensure_ascii=False),encoding='utf8');os.replace(q,p)

def floor(u):
 c=int(u['cost']);return math.ceil((c+210)*100/99)+math.ceil(c*.005)

def proceeds(p):return p-p//100-210

def soon(u,now):return (u.get('kind')=='food' or str(u.get('category','')).startswith('식품')) and 0<float(u.get('expires_at') or 0)-now<=43200

def harness_caps(report,groups,now):
 try:ts=datetime.strptime(report['at'],'%Y-%m-%d %H:%M').replace(tzinfo=timezone(timedelta(hours=9))).timestamp();lag=now-ts+float(report.get('replies',{}).get('clock_skew_s',0))
 except (KeyError,TypeError,ValueError):return {}
 if not -300<=lag<=1500:return {}
 caps={}
 for row in report.get('shelf',{}).get('expiring_full_price',[]):
  n=row.get('name');v=row.get('sale_price');g=row.get('grade')
  if not isinstance(n,str) or len(n)<4 or type(v)!=int or not 0<v<row.get('price',0):continue
  keys=[k for k,us in groups.items() if k[1]==g and any(soon(u,now) and str(u.get('name','')).startswith(n) for u in us)]
  if len(keys)==1:caps[keys[0]]=min(v,caps.get(keys[0],v))
 return caps

def ledger(client):
 def get(n):
  r=client.get('/api/ledger',params={'after':n});r.raise_for_status();j=r.json();return j if isinstance(j,list) else j.get('data',j.get('entries',j.get('ledger',[])))
 tail=get(-1)
 if not tail:return []
 end=int(tail[-1]['seq']);cur=max(0,end-7000);out=[]
 for _ in range(85):
  if cur>=end:return out
  page=get(cur)
  if not page:break
  nxt=int(page[-1]['seq'])
  if nxt<=cur:break
  out.extend(e for e in page if cur<int(e['seq'])<=end);cur=nxt
 raise ValueError('ledger paging incomplete; use mode=time_sale for harness corrections')

def run(args,kit):
 try:
  defaults=('public/catalog.json','loss_reservations.json','time_sale_losses.json')
  paths=tuple(Path(args.get(k,d)) for k,d in zip(('catalog_path','reserve_path','time_sale_path'),defaults))
  if kit.testing:
   if any(Path('tmp/test').resolve() not in p.resolve().parents for p in paths):raise ValueError('test path must be tmp/test')
  elif tuple(map(str,paths))!=defaults:raise ValueError('invalid path')
  p,rp,tp=paths;doc=load(p,{'items':[]});old=doc['items'];res=load(rp,[]);logs=load(tp,{})
  if not isinstance(res,list) or not isinstance(logs,dict):raise ValueError('invalid loss logs')
  only=args.get('mode')=='time_sale'
  if kit.testing:
   units=args['inventory'];now=args['now'];events=args.get('ledger_fixture',[]);report=args.get('harness_fixture',{});limits=args.get('limits_fixture',[30000,30000])
  else:
   report=load('harness_check.json',{});limits=[load(f,{}).get('max_loss_per_day',0) for f in ('owner_limits.json','agent_limits.json')]
   with httpx.Client(base_url=kit.market.rstrip('/'),timeout=5) as c:
    r=c.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')});r.raise_for_status();units=r.json()['units'];now=email.utils.parsedate_to_datetime(r.headers['date']).timestamp() if r.headers.get('date') else time.time()
    events=[] if only else ledger(c)
  groups=defaultdict(list);sales=defaultdict(list);our=defaultdict(list)
  for u in units:
   if u.get('sku') and u.get('unit') and u.get('grade') in ('A','B','C') and isinstance(u.get('cost'),(int,float)) and not u.get('sold') and not u.get('sold_at') and (not u.get('expires_at') or u['expires_at']>now):groups[u['sku'],u['grade']].append(u)
  for e in events:
   ts=float(e.get('ts',0));d=e.get('data') or {};v=d.get('amount',d.get('price'));k=(d.get('sku') or d.get('item'),d.get('grade'))
   if e.get('kind')!='settle' or e.get('round',4)!=4 or not now-86400<=ts<=now+10 or not isinstance(v,(int,float)) or v<=0:continue
   if ts>=now-43200:sales[k].append(v)
   if d.get('shop') in (kit.name,kit.shop_url,kit.address('shop')):our[k].append(ts)
  caps=harness_caps(report,groups,now);stamp=time.strftime('%Y-%m-%d %H:%M',time.gmtime(now+32400));day=stamp[:10]
  cap=max(0,min(int(args.get('max_loss_per_day',30000)),*map(int,limits)));spent=sum(int(x['loss']) for x in res if x.get('day')==day)
  reserved={x['unit']:int(x['loss']) for x in res if x.get('day')==day and x.get('active')};allowed=set(args.get('loss_units',[]))|set(reserved)
  prev={(x['sku'],x['grade']):x for x in old};priority={}
  for x in args.get('featured',[])+old:priority.setdefault((x['sku'],x['grade']),len(priority))
  out=[];changed=[];nloss=0;norefs=[]
  keys=list(prev) if only else sorted(groups,key=lambda k:(priority.get(k,len(priority)),k))
  for k in keys:
   us=sorted(groups.get(k,[]),key=lambda u:(u.get('expires_at') or float('inf'),u.get('supplied_at') or 0));old_row=prev.get(k,{})
   if only:
    if k not in caps:out.append(old_row);continue
    listed=set(old_row.get('units',[]));us=[u for u in us if u['unit'] in listed and soon(u,now)]
   if not us:continue
   first=us[0];low=floor(first);med=statistics.median(sales[k]) if sales[k] else None;b=sales[k[0],'B'];age=now-float(first.get('supplied_at') or now);slow=age>=86400 or len(us)>2*len(our[k]);eligible=age>=86400 or (age>=21600 and now-max(our[k],default=0)>=21600 and med and int(old_row.get('price',0))>med)
   desired=math.floor(med*(.97 if slow else .98)) if med else (math.floor(.8*statistics.median(b)) if k[1]=='C' and b else math.floor(.85*int(first.get('list_price') or low)))
   price=max(low,desired);tprice=None
   if soon(first,now):
    fallback=[v for g in ('A','B','C') for v in sales[k[0],g]]
    base=med or (statistics.median(fallback) if fallback else None)
    opts=([max(1,math.floor(base*.9))] if base else [])+([caps[k]] if k in caps else [])
    if opts:tprice=min(opts)
    elif old_row.get('time_sale'):tprice=int(old_row['price'])
    else:norefs.append(k[0])
   if tprice is not None:price=min(tprice,int(old_row['price'])) if only else tprice
   elif eligible and med and first['unit'] in allowed:price=math.floor(med*.97)
   chosen=[]
   for u in us:
    uid=u['unit'];loss=max(0,int(u['cost'])-proceeds(price))
    if tprice is not None and soon(u,now):
     key=f'{uid}:{price}'
     if key not in logs:
      logs[key]={'unit':uid,'sku':k[0],'price':price,'loss':loss,'at':stamp,'line':f'LOSS {stamp} {k[0]} {loss}','time_sale':True};nloss+=1
    elif price<floor(u):
     extra=max(0,loss-reserved.get(uid,0))
     if tprice is not None or not eligible or uid not in allowed or spent+extra>cap:continue
     if extra or uid not in reserved:res.append({'day':day,'unit':uid,'sku':k[0],'loss':extra,'active':True,'line':f'LOSS {stamp} {k[0]} {extra}'});spent+=extra;reserved[uid]=loss
    chosen.append(u)
   if not chosen:continue
   q=chosen[0];row={**old_row,'sku':k[0],'grade':k[1],'name':q.get('name',old_row.get('name',k[0])),'category':q.get('category',old_row.get('category','')),'price':price,'stock':len(chosen),'units':[u['unit'] for u in chosen],'expires_at':q.get('expires_at'),'warranty_hours':q.get('warranty_hours',old_row.get('warranty_hours',0))}
   if tprice is not None:row['time_sale']=True
   else:row.pop('time_sale',None)
   if tprice is not None and old_row.get('price')!=price:changed.append([k[0],k[1],old_row.get('price'),price])
   out.append(row)
  save(tp,logs);save(rp,res);save(p,{**doc,'items':out});return {'ok':True,'lines':len(out),'time_changes':changed[:12],'logged':nloss,'missing_median':norefs[:8],'reserved_loss':spent}
 except Exception as e:return {'ok':False,'error':str(e)[:250]}
