import email.utils,json,math,os,re,statistics,time
from collections import defaultdict
from pathlib import Path
import httpx

def floor(u):
 c=int(u['cost']);return math.ceil((c+210)*100/99)+math.ceil(c*.005)

def load(p,default):
 try:return json.loads(Path(p).read_text(encoding='utf8'))
 except FileNotFoundError:return default

def save(p,obj):
 p.parent.mkdir(parents=True,exist_ok=True);q=str(p)+'.next'
 with open(q,'w',encoding='utf8') as f:json.dump(obj,f,ensure_ascii=False)
 os.replace(q,p)

def ledger_12h(get,now):
 tail=get(-1);seq=max(0,int(tail[-1]['seq'])-7000) if tail else 0;end=int(tail[-1]['seq']) if tail else 0;out=[]
 for _ in range(30):
  if seq>=end:break
  page=get(seq)
  if not page:break
  n=int(page[-1]['seq'])
  if n<=seq:raise ValueError('nonadvancing ledger cursor')
  out.extend(e for e in page if seq<int(e['seq'])<=end and now-43200<=float(e.get('ts',0))<=now+10)
  seq=n
 else:
  if seq<end:raise ValueError('ledger paging incomplete')
 return out

def run(args,kit):
 try:
  p=Path(args.get('catalog_path','public/catalog.json'));rp=Path(args.get('reserve_path','loss_reservations.json'));tp=Path(args.get('time_sale_path','time_sale_losses.json'))
  if kit.testing:
   if any(Path('tmp/test').resolve() not in f.resolve().parents for f in (p,rp,tp)):raise ValueError('test path must be tmp/test')
  elif tuple(map(str,(p,rp,tp)))!=('public/catalog.json','loss_reservations.json','time_sale_losses.json'):raise ValueError('invalid path')
  old=load(p,{}).get('items',[]);reservations=load(rp,[]);time_losses=load(tp,{})
  if not isinstance(reservations,list) or not isinstance(time_losses,dict):raise ValueError('invalid reservations or time sale log')
  if kit.testing:
   units=args['inventory'];now=args.get('now',time.time());ledger=args['ledger_fixture'];limits=args.get('limits_fixture',[30000,30000]);page_size=args.get('page_size',500)
   if ledger and all('seq' in e for e in ledger):ledger=ledger_12h(lambda after:ledger[-1:] if after==-1 else [e for e in ledger if e['seq']>after][:page_size],now)
  else:
   limits=[load(f,{}).get('max_loss_per_day',0) for f in ('agent_limits.json','owner_limits.json')]
   with httpx.Client(base_url=kit.market.rstrip('/'),timeout=8) as client:
    r=client.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')});r.raise_for_status();units=r.json()['units'];now=time.time()
    if r.headers.get('date'):now=email.utils.parsedate_to_datetime(r.headers['date']).timestamp()
    def get(after):
     r=client.get('/api/ledger',params={'after':after});r.raise_for_status();obj=r.json();return obj if isinstance(obj,list) else obj.get('data',obj.get('entries',obj.get('ledger',[])))
    ledger=ledger_12h(get,now)
  if not isinstance(ledger,list) or not isinstance(units,list):raise ValueError('inventory/ledger invalid')
  sales=defaultdict(list);last_ours={}
  for e in ledger:
   ts=float(e.get('ts',0))
   if e.get('kind')!='settle' or e.get('round',4)!=4 or not now-43200<=ts<=now+10:continue
   d=e.get('data') or {};sku=d.get('sku') or d.get('item');grade=d.get('grade');price=d.get('amount',d.get('price'))
   if isinstance(sku,str) and grade in ('A','B','C') and isinstance(price,(int,float)) and price>0:
    sales[(sku,grade)].append(price)
    if d.get('shop') in (kit.name,kit.shop_url):last_ours[(sku,grade)]=max(last_ours.get((sku,grade),0),ts)
  groups=defaultdict(list)
  for u in units:
   if u.get('sku') and u.get('grade') in ('A','B','C') and u.get('unit') and isinstance(u.get('cost'),(int,float)) and not u.get('sold') and not u.get('sold_at') and (not u.get('expires_at') or u['expires_at']>now):groups[(u['sku'],u['grade'])].append(u)
  def soon(u):return u.get('kind')=='food' and u.get('expires_at') and 0<u['expires_at']-now<=43200
  previous={(x['sku'],x['grade']):x for x in old};priority={}
  for x in args.get('featured',[])+old:priority.setdefault((x['sku'],x['grade']),len(priority))
  stamp=time.strftime('%Y-%m-%d %H:%M',time.gmtime(now+32400));day=stamp[:10];cap=max(0,min(int(args.get('max_loss_per_day',30000)),*(int(v) for v in limits)));spent=sum(int(x['loss']) for x in reservations if x.get('day')==day)
  allowed=set(args.get('loss_units',[]));allowed.update(x['unit'] for x in reservations if x.get('day')==day and x.get('active'))
  out=[];excluded=0;added=[];new_time=[];time_count=0;no_median=[]
  for sku,grade in sorted(groups,key=lambda k:(priority.get(k,len(priority)),k)):
   us=sorted(groups[(sku,grade)],key=lambda u:(u.get('expires_at') or float('inf'),u.get('supplied_at') or 0));first=us[0];low=floor(first)
   ps=sales[(sku,grade)];b=sales[(sku,'B')];med=statistics.median(ps) if ps else None;bmed=statistics.median(b) if b else None
   food_sales=[v for g in ('A','B','C') for v in sales[(sku,g)]] if soon(first) else []
   time_med=(med or (statistics.median(food_sales) if food_sales else None)) if soon(first) else None
   age=now-float(first.get('supplied_at') or now);no_recent=now-last_ours.get((sku,grade),0)>=21600
   if med:desired=math.floor(med*(.97 if age>=86400 else .98))
   elif grade=='C':desired=math.floor(.8*bmed) if bmed else math.floor(.85*int(first.get('list_price') or low))
   else:desired=low
   price=max(low,desired);loss_used=False
   if time_med:
    price=max(1,math.floor(time_med*9/10));time_count+=1
   elif soon(first):no_median.append(sku)
   eligible=age>=86400 or (age>=21600 and no_recent and previous.get((sku,grade),{}).get('price',0)>(med or float('inf')))
   if not time_med and med and first['unit'] in allowed and eligible and low>desired:
    candidate=max(math.ceil(med*.97),desired);loss=low-candidate
    prior=next((x for x in reservations if x.get('day')==day and x.get('unit')==first['unit'] and x.get('active')),None)
    if prior and 0<loss<=int(prior['loss']) and spent<=cap:price=candidate;loss_used=True
    elif not prior and loss>0 and spent+loss<=cap:
     price=candidate;loss_used=True;rec={'day':day,'unit':first['unit'],'sku':sku,'grade':grade,'loss':loss,'price':price,'active':True};reservations.append(rec);added.append(rec);spent+=loss
   selected=[]
   for u in us:
    if time_med and not soon(u):excluded+=1;continue
    if floor(u)>price and not (time_med or (loss_used and u['unit']==first['unit'])):excluded+=1;continue
    selected.append(u)
    if time_med:
     loss=max(0,int(u['cost'])-(price-price//100-210));key=str(u['unit'])
     if loss and time_losses.get(key,{}).get('price')!=price:
      line=f'LOSS {stamp} {sku} {loss}';time_losses[key]={'line':line,'price':price,'loss':loss,'sku':sku,'type':'TIME SALE','status':'offered'};new_time.append(line)
   name=re.sub(r'(?:1\+\+|1\+|특|상|A|B|C)\s*등급','',first.get('name') or sku,flags=re.I).strip().strip('/').strip() or sku
   out.append({'sku':sku,'name':name,'category':first.get('category') or '', 'grade':grade,'price':price,'stock':len(selected),'units':[u['unit'] for u in selected],'expires_at':min((u['expires_at'] for u in selected if u.get('expires_at')),default=None),'warranty_hours':max(0,int(previous.get((sku,grade),{}).get('warranty_hours') or 0)),**({'time_sale':True} if time_med else {})})
  if added:save(rp,reservations)
  if new_time:save(tp,time_losses)
  save(p,{'items':out})
  return {'ok':True,'count':len(out),'ledger_entries':len(ledger),'excluded_count':excluded,'expiry_floor_blocks':[],'time_sale_count':time_count,'expiry_no_median':no_median[:6],'time_sale_losses':new_time[:8],'loss_reserved_today':spent,'new_loss_reservations':added[:6],'published':True}
 except Exception as e:return {'ok':False,'error':type(e).__name__+': '+str(e)[:230]}
