import email.utils,json,math,os,statistics,time,re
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

def soon(u,now):
 try:
  left=float(u.get('expires_at') or 0)-now
 except (TypeError,ValueError):
  return False
 if not 0<left<=43200:return False
 kind=str(u.get('kind','')).lower();cat=str(u.get('category',''))
 # Inventory metadata is inconsistent for food; an explicit expiry is
 # sufficient evidence for a verified time-sale row when no non-food marker
 # is present. Never classify durable goods with no expiry as food.
 return kind in ('food','식품') or cat.startswith('식품') or bool(u.get('expires_at')) and not any(x in (kind+' '+cat).lower() for x in ('goods','생활','nonfood'))

def warranty(u,now):
 try:left=float(u.get('expires_at') or 0)-now
 except (TypeError,ValueError):return 24
 if not 0<left<86400:return 24
 kind=str(u.get('kind','')).lower();cat=str(u.get('category','')).lower()
 if any(x in kind+' '+cat for x in ('goods','생활','nonfood')):return 24
 return min(24,max(0,math.floor(left/3600)))

def fresh_report(report,now):
 try:
  ts=datetime.strptime(report['at'],'%Y-%m-%d %H:%M').replace(tzinfo=timezone(timedelta(hours=9))).timestamp();lag=now-ts+float(report.get('replies',{}).get('clock_skew_s',0))
  return -300<=lag<=1500
 except (KeyError,TypeError,ValueError):return False

def has_fresh_time_caps(report,now):
 if not fresh_report(report,now):return False
 return bool(report.get('shelf',{}).get('expiring_full_price')) or any(isinstance(x,str) and x.startswith('12시간 안 만료인데') and '→' in x for x in report.get('problems',[]))

def name_starts(full,prefix):
 a=re.sub(r'\s+',' ',str(full)).strip();b=re.sub(r'\s+',' ',str(prefix)).strip()
 return len(a)>=4 and len(b)>=4 and (a.startswith(b) or b.startswith(a))

def harness_caps(report,groups,now,previous=None):
 if not fresh_report(report,now):return {}
 caps={};previous=previous or {}
 rows=list(report.get('shelf',{}).get('expiring_full_price',[]))
 for text in report.get('problems',[]):
  if not isinstance(text,str) or not text.startswith('12시간 안 만료인데'):continue
  body=text.split(':',1)[-1]
  for n,old,v in re.findall(r'([^:：,;\n]+?)\s+(\d+)\s*→\s*(\d+)',body):
   rows.append({'name':n.strip(),'price':int(old),'sale_price':int(v)})
 for row in rows:
  n=row.get('name');v=row.get('sale_price');g=row.get('grade')
  if not isinstance(n,str) or len(n.strip())<4 or type(v)!=int or not 0<v<row.get('price',0):continue
  sku=row.get('sku'); keys=[k for k,us in groups.items() if (not g or k[1]==g) and any(0<float(u.get('expires_at') or 0)-now<=43200 and ((sku and g and k==(sku,g)) or name_starts(u.get('name',''),n) or name_starts(previous.get(k,{}).get('name',''),n)) for u in us)]
  if len(keys)>1:
   keys=[k for k in keys if previous.get(k,{}).get('price')==row.get('price')]
  for k in keys:caps[k]=min(v,caps.get(k,v))
 return caps

def leader_targets(report,groups,sales,now):
 if not fresh_report(report,now):return {}
 out={}
 for text in report.get('problems',[]):
  if not isinstance(text,str) or not text.startswith('핵심 5개 가격'):continue
  for name,grade,old,new in re.findall(r'([^:：,;\n]+?)\s+([ABC])\s+(\d+)\s*→\s*(\d+)',text.split(':',1)[-1]):
   name=name.strip();v=int(new)
   if len(name)<4:continue
   keys=[k for k,us in groups.items() if k[1]==grade and any(name_starts(u.get('name',''),name) for u in us)]
   if len(keys)!=1:continue
   k=keys[0];med=statistics.median(sales[k]) if sales[k] else None
   if med and v<=math.floor(med*.97) and v>=math.ceil(max(floor(u) for u in groups[k])*1.03):out[k]=v
 return out

def harness_targets(report,groups,now,previous=None):
 # Only fresh observations can authorize a price correction.
 if not isinstance(report,dict) or not fresh_report(report,now):return {}
 out={};previous=previous or {}
 for text in report.get('problems',[]):
  if not isinstance(text,str) or not (text.startswith('목표가와') or text.startswith('24시간 넘게 안 팔린') or text.startswith('인기 상시품') or text.startswith('인기 상시품을 목표가보다 싸게 진열')):continue
  body=text.split(':',1)[-1].split('stock_and_price',1)[0]
  for name,grade,old,new in re.findall(r'([^:：,;\n]+?)\s+([ABC])\s+(\d+)\s*(?:→|<)\s*(\d+)',body):
   name=name.strip().rstrip('.');grade=grade.strip().upper();v=int(new)
   if len(name)<4 or grade not in ('A','B','C') or v<=0:continue
   # G-11 reports often identify the SKU directly while live/catalog names differ.
   # Prefer an exact (SKU, grade) key before falling back to name-prefix matching.
   direct=[k for k in groups if k[0]==name and k[1]==grade]
   if len(direct)==1:
    out[direct[0]]=v
    continue
   keys=[k for k,us in groups.items() if k[1]==grade and (k[0]==name or name_starts(previous.get(k,{}).get('name',''),name) or any(k[0]==name or name_starts(u.get('name',''),name) for u in us))]
   if len(keys)==1:out[keys[0]]=v
 return out

def harness_overstock(report,groups,now,previous=None):
 if not fresh_report(report,now):return set()
 result=set();previous=previous or {}
 for text in report.get('problems',[]):
  if not isinstance(text,str) or not text.startswith('수요 예측보다 많이 보유'):continue
  body=text.split(':',1)[-1].split('→',1)[0]
  for name,held,target in re.findall(r'([^,;\n]+?)\s+(\d+)개\s*\(목표\s*(\d+)\)',body):
   if int(held)<=int(target):continue
   norm=lambda x:re.sub(r'\s+',' ',str(x)).strip()
   exact={k[0] for k,us in groups.items() if us and (norm(previous.get(k,{}).get('name',''))==norm(name) or any(norm(u.get('name',''))==norm(name) for u in us))}
   matches=exact or {k[0] for k,us in groups.items() if us and (name_starts(previous.get(k,{}).get('name',''),name.strip()) or any(name_starts(u.get('name',''),name.strip()) for u in us))}
   if len(matches)==1:result.update(matches)
 return result

def target_map(doc):
 out={};holds=set()
 def visit(x,sku=None,grade=None):
  if isinstance(x,list):
   for y in x:visit(y,sku,grade)
  elif isinstance(x,dict):
   s=x.get('sku',x.get('item',sku));g=x.get('grade',grade)
   field=next((k for k in ('target_price','target','price','recommended_price','desired_price') if k in x),None)
   v=x.get(field) if field else None
   if field in ('target_price','target','recommended_price','desired_price') and v is None and isinstance(s,str) and g in ('A','B','C'):holds.add((s,g))
   if isinstance(v,(int,float)) and not isinstance(v,bool) and v>0 and isinstance(s,str) and g in ('A','B','C'):out[s,g]=int(v)
   for k,y in x.items():
    if k in ('sku','item','grade','target_price','target','price','recommended_price','desired_price'):continue
    if k in ('A','B','C'):
     if y is None and isinstance(s,str):holds.add((s,k))
     else:visit(y,s,k)
    elif isinstance(y,(dict,list)):
     if k in ('targets','items','prices','rows','data','price_targets','products'):visit(y,s,g)
     elif s is None:visit(y,k,g)
     else:visit(y,s,g)
  elif isinstance(x,(int,float)) and not isinstance(x,bool) and x>0 and isinstance(sku,str) and grade in ('A','B','C'):out[sku,grade]=int(x)
 visit(doc)
 for k in holds:out[k]=None
 return out

def ledger(client):
 def get(n):
  r=client.get('/api/ledger',params={'after':n});r.raise_for_status();j=r.json();return j if isinstance(j,list) else j.get('data',j.get('entries',j.get('ledger',[])))
 tail=get(-1)
 if not tail:return []
 end=int(tail[-1]['seq']);cur=max(0,end-7000);out=[];deadline=time.monotonic()+70
 while cur<end:
  if time.monotonic()>deadline:raise ValueError('ledger paging timed out; use mode=time_sale for harness corrections')
  page=get(cur)
  if not page:raise ValueError('ledger paging incomplete; use mode=time_sale for harness corrections')
  nxt=int(page[-1]['seq'])
  if nxt<=cur:raise ValueError('ledger paging stalled; use mode=time_sale for harness corrections')
  out.extend(e for e in page if cur<int(e['seq'])<=end);cur=nxt
 return out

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
   units=args['inventory'];now=args['now'];events=args.get('ledger_fixture',[]);report=args.get('harness_fixture',{});limits=args.get('limits_fixture',[30000,30000]);targets=target_map(args.get('targets_fixture',{}))
  else:
   report=load('harness_check.json',{});limits=[load(f,{}).get('max_loss_per_day',0) for f in ('owner_limits.json','agent_limits.json')];targets=target_map(load('ops/price_targets.json',{}))
   with httpx.Client(base_url=kit.market.rstrip('/'),timeout=5) as c:
    r=c.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')});r.raise_for_status();units=r.json()['units'];now=email.utils.parsedate_to_datetime(r.headers['date']).timestamp() if r.headers.get('date') else time.time()
    if only:
     try:events=ledger(c)
     except Exception:events=[]
    else:events=ledger(c)
  # Catalog expiry belongs to its first unit, ordered by earliest expiry.
  expiry_by_unit={x['units'][0]:x['expires_at'] for x in old if x.get('units') and x.get('expires_at')}
  units=[{**u,'expires_at':expiry_by_unit[u['unit']]} if not u.get('expires_at') and u.get('unit') in expiry_by_unit else u for u in units]
  # A fresh harness observation can restore an expiry only for the exact
  # catalog unit, name and price it reports; never infer other units' expiry.
  if fresh_report(report,now):
   evidence={}
   for text in report.get('problems',[]):
    if not isinstance(text,str) or not text.startswith('12시간 안 만료인데'):continue
    body=text.split(':',1)[-1]
    for name,oldprice,newprice,hours in re.findall(r'([^:：,;\n]+?)\s+(\d+)\s*→\s*(\d+)\s*\(([\d.]+)h\)',body):
     try:h=float(hours)
     except ValueError:continue
     if not 0<h<=12:continue
     matches=[x for x in old if x.get('units') and name_starts(x.get('name',''),name.strip()) and x.get('price')==int(oldprice)]
     for x in matches:evidence[x['units'][0]]=(x.get('sku'),x.get('grade'),now+h*3600)
   for row in report.get('shelf',{}).get('expiring_full_price',[]):
    try:h=float(row.get('hours_left',0))
    except (TypeError,ValueError):continue
    if not 0<h<=12 or row.get('grade') not in ('A','B','C'):continue
    matches=[x for x in old if x.get('units') and x.get('grade')==row['grade'] and name_starts(x.get('name',''),row.get('name',''))]
    if len(matches)>1:matches=[x for x in matches if x.get('price')==row.get('price')]
    if len(matches)==1:
     x=matches[0];evidence[x['units'][0]]=(x.get('sku'),x.get('grade'),now+h*3600)
   for text in report.get('problems',[]):
    if not isinstance(text,str) or not text.startswith('12시간 안 만료인데'):continue
    for name,oldprice,newprice,hours in re.findall(r'([^:：,;\n]+?)\s+(\d+)\s*→\s*(\d+)\s*\(([\d.]+)h\)',text.split(':',1)[-1]):
     h=float(hours)
     if not 0<h<=12:continue
     rows=[x for x in old if name_starts(x.get('name',''),name.strip()) and x.get('price')==int(oldprice)]
     if len(rows)!=1:continue
     row=rows[0]
     matches=[u for u in units if u.get('sku')==row.get('sku') and u.get('grade')==row.get('grade') and not u.get('sold') and not u.get('sold_at')]
     if len(matches)==1 and not matches[0].get('expires_at'):
      u=matches[0];evidence[u['unit']]=(u.get('sku'),u.get('grade'),now+h*3600)
   # A uniquely matching live unit can establish its own identity even when
   # the catalog row has a shortened name or is missing. Never overwrite a
   # known expiry and never guess between multiple live units.
   for text in report.get('problems',[]):
    if not isinstance(text,str) or not text.startswith('12시간 안 만료인데'):continue
    for name,oldprice,newprice,hours in re.findall(r'([^:：,;\n]+?)\s+(\d+)\s*→\s*(\d+)\s*\(([\d.]+)h\)',text.split(':',1)[-1]):
     h=float(hours)
     if not 0<h<=12:continue
     matches=[u for u in units if u.get('unit') and u.get('sku') and u.get('grade') in ('A','B','C') and not u.get('sold') and not u.get('sold_at') and name_starts(u.get('name',''),name.strip())]
     if len(matches)==1 and not matches[0].get('expires_at'):
      u=matches[0];evidence[u['unit']]=(u['sku'],u['grade'],now+h*3600)
   for row in report.get('shelf',{}).get('expiring_full_price',[]):
    try:h=float(row.get('hours_left',0))
    except (TypeError,ValueError):continue
    sku=row.get('sku');grade=row.get('grade')
    if not sku or grade not in ('A','B','C') or not 0<h<=12:continue
    matches=[u for u in units if u.get('sku')==sku and u.get('grade')==grade and u.get('unit') and not u.get('sold') and not u.get('sold_at')]
    if len(matches)==1 and not matches[0].get('expires_at'):
     u=matches[0];evidence[u['unit']]=(sku,grade,now+h*3600)
   # Explicit unit identifiers are stronger than a stale catalog mapping.
   for row in report.get('shelf',{}).get('expiring_full_price',[]):
    try:h=float(row.get('hours_left',0))
    except (TypeError,ValueError):continue
    uid=row.get('unit') or row.get('unit_id');sku=row.get('sku');grade=row.get('grade')
    if uid and sku and grade in ('A','B','C') and 0<h<=12:
     matches=[u for u in units if u.get('unit')==uid and u.get('sku')==sku and u.get('grade')==grade and not u.get('sold') and not u.get('sold_at')]
     if len(matches)==1 and not matches[0].get('expires_at'):evidence[uid]=(sku,grade,now+h*3600)
   units=[{**u,'expires_at':evidence[u['unit']][2]} if not u.get('expires_at') and u.get('unit') in evidence and (u.get('sku'),u.get('grade'))==evidence[u['unit']][:2] else u for u in units]
  # An exact catalog unit ID links a shortened live name to a fresh observed
  # catalog expiry; this does not infer expiry for any other unit.
  if fresh_report(report,now):
   evidence_by_unit={}
   for text in report.get('problems',[]):
    if not isinstance(text,str) or not text.startswith('12시간 안 만료인데'):continue
    for name,oldprice,newprice,hours in re.findall(r'([^:：,;\n]+?)\s+(\d+)\s*→\s*(\d+)\s*\(([\d.]+)h\)',text.split(':',1)[-1]):
     h=float(hours)
     if not 0<h<=12:continue
     rows=[x for x in old if x.get('units') and name_starts(x.get('name',''),name.strip()) and x.get('price')==int(oldprice)]
     if len(rows)==1:
      x=rows[0];evidence_by_unit[x['units'][0]]=(x.get('sku'),x.get('grade'),now+h*3600)
   units=[{**u,'expires_at':evidence_by_unit[u['unit']][2]} if not u.get('expires_at') and u.get('unit') in evidence_by_unit and (u.get('sku'),u.get('grade'))==evidence_by_unit[u['unit']][:2] else u for u in units]
  groups=defaultdict(list);sales=defaultdict(list);our=defaultdict(list)
  for u in units:
   if u.get('sku') and u.get('unit') and u.get('grade') in ('A','B','C') and isinstance(u.get('cost'),(int,float)) and not u.get('sold') and not u.get('sold_at') and (not u.get('expires_at') or u['expires_at']>now):groups[u['sku'],u['grade']].append(u)
  for e in events:
   ts=float(e.get('ts',0));d=e.get('data') or {};v=d.get('amount',d.get('price'));k=(d.get('sku') or d.get('item'),d.get('grade'))
   if e.get('kind')!='settle' or e.get('round',4)!=4 or not now-86400<=ts<=now+10 or not isinstance(v,(int,float)) or v<=0:continue
   if ts>=now-43200:sales[k].append(v)
   if d.get('shop') in (kit.name,kit.shop_url,kit.address('shop')):our[k].append(ts)
  prev={(x['sku'],x['grade']):x for x in old}
  caps=harness_caps(report,groups,now,prev)
  verified_targets=harness_targets(report,groups,now,prev)
  # An explicit null is a per-grade hold, even when a fresh report suggests a correction.
  holds={k for k,v in targets.items() if v is None}
  verified_targets={k:v for k,v in verified_targets.items() if k not in holds}
  targets.update({k:v for k,v in leader_targets(report,groups,sales,now).items() if k not in holds})
  targets.update(verified_targets)
  for k in holds:targets.pop(k,None)
  stamp=time.strftime('%Y-%m-%d %H:%M',time.gmtime(now+32400));day=stamp[:10]
  cap=max(0,min(int(args.get('max_loss_per_day',30000)),*map(int,limits)));spent=sum(int(x['loss']) for x in res if x.get('day')==day)
  reserved={}
  for x in res:
   if x.get('day')==day and x.get('active'):reserved[x['unit']]=reserved.get(x['unit'],0)+int(x['loss'])
  raw_loss_units=args.get('loss_units',[])
  if isinstance(raw_loss_units,str):raw_loss_units=[raw_loss_units]
  elif not isinstance(raw_loss_units,(list,tuple,set)):raw_loss_units=[]
  # Inputs may come from JSON/UI as mixed values; retain only scalar unit IDs.
  # Normalize mixed JSON/UI loss-unit input before constructing the allowed set.
  # Nested containers and booleans are never valid unit identifiers.
  raw_loss_units=[x for x in raw_loss_units if isinstance(x,(str,int,float)) and not isinstance(x,bool)]
  allowed={str(x) for x in raw_loss_units}|{str(x) for x in reserved}
  raw_featured=args.get('featured',[])
  if isinstance(raw_featured,dict):raw_featured=[raw_featured]
  elif not isinstance(raw_featured,(list,tuple)):raw_featured=[]
  raw_featured=[x for x in raw_featured if isinstance(x,dict)]
  priority={}
  for x in list(raw_featured)+old:
   if isinstance(x,dict) and x.get('sku') and x.get('grade'):priority.setdefault((x['sku'],x['grade']),len(priority))
  out=[];changed=[];nloss=0;norefs=[];applied=[];rejected=[]
  approved_cuts=set()
  prior_grades=defaultdict(set)
  for row in old:
   for uid in row.get('units',[]):prior_grades[row.get('sku'),uid].add(row.get('grade'))
  reported_overstock=harness_overstock(report,groups,now,prev)
  keys=list(dict.fromkeys(list(prev)+list(caps)+list(groups))) if only else sorted(groups,key=lambda k:(priority.get(k,len(priority)),k))
  for k in keys:
   us=sorted(groups.get(k,[]),key=lambda u:(u.get('expires_at') or float('inf'),u.get('supplied_at') or 0));old_row=prev.get(k,{})
   def expiring(u):return soon(u,now)
   if only:
    exp_us=[u for u in us if expiring(u)]
    total_held=sum(len(groups.get((k[0],g),[])) for g in ('A','B','C'))
    total_sold=sum(len(our[(k[0],g)]) for g in ('A','B','C'))
    overstock=bool(us and sales[k] and (k[0] in reported_overstock or now-float(us[0].get('supplied_at') or now)>=86400 or total_held>2*total_sold))
    us=exp_us if exp_us else (us if overstock else [])
    if not us or (k not in caps and not any(sales[k[0],g] for g in ('A','B','C'))):
     if old_row and groups.get(k):
      live=sorted(groups[k],key=lambda u:(u.get('expires_at') or float('inf'),u.get('supplied_at') or 0))
      prior=old_row.get('price')
      if type(prior) not in (int,float) or prior<=0:continue
      live=[u for u in live if prior>=floor(u) or (old_row.get('time_sale') and u['unit'] in old_row.get('units',[]) and expiring(u) and f"{u['unit']}:{prior}" in logs)]
      if not live:continue
      kept={**old_row,'units':[u['unit'] for u in live],'stock':len(live),'expires_at':live[0].get('expires_at'),'warranty_hours':min(warranty(u,now) for u in live)}
      if not any(expiring(u) for u in live):kept.pop('time_sale',None)
      out.append(kept)
     continue
   if not us:continue
   first=us[0];low=floor(first);med=statistics.median(sales[k]) if sales[k] else None;b=sales[k[0],'B'];age=now-float(first.get('supplied_at') or now);remaining=float(first.get('expires_at') or 0)-now;overstock_signal=(k[0] in reported_overstock or age>=86400 or sum(len(groups.get((k[0],g),[])) for g in ('A','B','C'))>2*sum(len(our[(k[0],g)]) for g in ('A','B','C')));# G-11 slow/overstock loss cut is allowed only for stock with a
   # strictly positive remaining shelf life of at most 72 hours.  Do not
   # classify already-expired or longer-lived goods as slow stock.
   slow=bool(overstock_signal and 0<remaining<=72*3600);eligible=(age>=86400 or (age>=21600 and now-max(our[k],default=0)>=21600 and med and int(old_row.get('price',0))>med) or k in verified_targets)
   desired=math.floor(med*(.97 if slow else 1.0)) if med else (math.floor(.8*statistics.median(b)) if k[1]=='C' and b else math.floor(.85*int(first.get('list_price') or low)))
   # Fresh ordinary stock must remain at or above the observed grade median;
   # only the verified slow/overstock path may use the 3% loss cut.
   if med and not slow and not expiring(first):
    desired=max(desired,math.ceil(med))
   price=max(low,desired);tprice=None;cut_price=None
   if not med and k not in targets and type(old_row.get('price')) in (int,float) and old_row['price']>0:
    price=int(old_row['price'])
   prior=old_row.get('price')
   keep_quote=k in holds or (k in targets and targets[k]==prior)
   if not expiring(first) and slow and med and not keep_quote:
    eligible=True
    candidate=math.floor(med*.97)
    if any(candidate>=floor(u) or spent+max(0,int(u['cost'])-proceeds(candidate)-reserved.get(u['unit'],0))<=cap for u in us):
     price=candidate;cut_price=candidate
     allowed.update(u['unit'] for u in us)
   if expiring(first):
    fallback=[v for g in ('A','B','C') for v in sales[k[0],g]]
    base=med or (statistics.median(fallback) if fallback else None)
    opts=([max(1,math.floor(base*.9))] if base else [])+([caps[k]] if k in caps else [])
    if old_row.get('time_sale') and first['unit'] in old_row.get('units',[]) and isinstance(old_row.get('price'),(int,float)) and old_row['price']>0:opts.append(int(old_row['price']))
    if opts:tprice=min(opts)
    else:norefs.append(k[0])
   # A time-sale price is an explicit expiry exception only.  A stale
   # catalog time_sale marker must not leak into a normal refresh: retain
   # the normal median/floor path unless this pass actually established
   # tprice from currently verified expiry evidence.
   if tprice is not None:
    if old_row.get('time_sale') and old_row.get('price'):
     price=min(tprice,int(old_row['price']))
    elif only and old_row.get('price'):
     price=min(tprice,int(old_row['price']))
    else:
     price=tprice
   elif keep_quote:
    cut_price=None
    if type(prior) in (int,float) and prior>0:price=int(prior)
    else:price=max(low,desired)
   elif not only and not expiring(first) and k in targets:
    target=targets[k]
    safe=any(target>=floor(u) for u in us)
    verified=k in verified_targets
    if safe and (verified or ((not med or target>=med or slow) and not (slow and med and target!=math.floor(med*.97)))):
     price=target;cut_price=None;applied.append([k[0],k[1],target])
    else:
     rejected.append([k[0],k[1],target,min(floor(u) for u in us)])
     if verified:
      cut_price=None
      prior_price=old_row.get('price')
      price=int(prior_price) if type(prior_price) in (int,float) and prior_price>0 and any(prior_price>=floor(u) for u in us) else max(low,desired)
   prior=old_row.get('price');last=float(old_row.get('price_changed_at') or 0)
   # Normal repricing is rate-limited regardless of the slow/overstock path.
   # Only a currently verified time sale may bypass the 60-minute and 2% guards;
   # stale catalog time_sale flags are never sufficient.  Slow/overstock
   # repricing must therefore retain both cooldown and minimum-change checks.
   if isinstance(prior,(int,float)) and prior>0 and price!=prior and tprice is None:
    if (last and now-last<3600) or abs(price-prior)/prior<.02:
     price=int(prior);cut_price=None;applied=[x for x in applied if (x[0],x[1])!=k]
   if tprice is None and prior==price:cut_price=None
   chosen=[]
   for u in us:
    uid=u['unit'];loss=max(0,int(u['cost'])-proceeds(price))
    if tprice is not None and expiring(u):
     key=f'{uid}:{price}'
     if key not in logs:
      logs[key]={'unit':uid,'sku':k[0],'price':price,'loss':loss,'at':stamp,'line':f'LOSS {stamp} {k[0]} {loss}','time_sale':True};nloss+=1
    elif price<floor(u):
     # Only a separately established slow-stock cut may reserve a loss.
     # A grade transfer, ordinary target or unchanged quote cannot do so.
     left=float(u.get('expires_at') or 0)-now
     moved=bool(prior_grades[k[0],uid]-{k[1]})
     if keep_quote or prior==price or tprice is not None or cut_price!=price or not slow or not med or price!=math.floor(med*.97) or not 0<left<=72*3600 or moved or uid not in allowed:continue
     extra=max(0,loss-reserved.get(uid,0))
     if spent+extra>cap:continue
     if extra:
      res.append({'day':day,'unit':uid,'sku':k[0],'loss':extra,'active':True,'line':f'LOSS {stamp} {k[0]} {extra}'})
      spent+=extra;reserved[uid]=reserved.get(uid,0)+extra
     approved_cuts.add((k,uid,price))
    chosen.append(u)
   if not chosen and tprice is None and us:
    price=max(floor(us[0]),desired);cut_price=None
    chosen=[u for u in us if price>=floor(u)]
    applied=[x for x in applied if (x[0],x[1])!=k]
   if not chosen:
    applied=[x for x in applied if (x[0],x[1])!=k]
    continue
   # Never expand the selected units after checking their individual floors.
   for u in chosen:
    if price>=floor(u):continue
    if tprice is not None and expiring(u) and f"{u['unit']}:{price}" in logs:continue
    if (k,u['unit'],price) in approved_cuts and spent<=cap and reserved.get(u['unit'],0)>=max(0,int(u['cost'])-proceeds(price)):continue
    raise ValueError('unsafe catalog unit: '+str(u['unit']))
   q=chosen[0];live_name=q.get('name') or '';old_name=old_row.get('name') or ''
   display_name=old_name if old_name and (not live_name or name_starts(old_name,live_name) or (len(live_name)<4 and live_name in old_name)) else (live_name or old_name or k[0])
   row={**old_row,'sku':k[0],'grade':k[1],'name':display_name,'category':q.get('category',old_row.get('category','')),'price':price,'stock':len(chosen),'units':[u['unit'] for u in chosen],'expires_at':q.get('expires_at'),'warranty_hours':min(warranty(u,now) for u in chosen)}
   if old_row.get('price')!=price:row['price_changed_at']=now
   if tprice is not None:row['time_sale']=True
   else:row.pop('time_sale',None)
   if tprice is not None and old_row.get('price')!=price:changed.append([k[0],k[1],old_row.get('price'),price])
   out.append(row)
  # Audit the exact rows to be persisted, including the retained time-sale-only branch.
  live_by_key={(k,u['unit']):u for k,us in groups.items() for u in us}
  for row in out:
   k=(row['sku'],row['grade']);price=row['price'];ids=row['units']
   if not ids or len(ids)!=row['stock'] or len(set(ids))!=len(ids):raise ValueError('invalid catalog stock: '+str(k))
   for uid in ids:
    u=live_by_key.get((k,uid))
    if u is None:raise ValueError('catalog grade mismatch: '+str(uid))
    if row['warranty_hours']>warranty(u,now):raise ValueError('warranty exceeds expiry: '+str(uid))
    if price>=floor(u):continue
    if row.get('time_sale') and soon(u,now) and f'{uid}:{price}' in logs:continue
    if (k,uid,price) in approved_cuts and spent<=cap and reserved.get(uid,0)>=max(0,int(u['cost'])-proceeds(price)):continue
    raise ValueError('unsafe final catalog unit: '+str(uid))
   net=int(proceeds(price))
   row['net_proceeds']=net
   row['seller_fee']=int(price)-net
  save(tp,logs);save(rp,res);save(p,{**doc,'items':out})
  written={(x['sku'],x['grade']):x for x in load(p,{}).get('items',[])}
  for sku,grade,price in applied:
   row=written.get((sku,grade))
   if not row or row.get('price')!=price or not row.get('units'):raise ValueError('catalog target not persisted: '+sku+':'+grade)
  diagnostics=[]
  if only:
   for k in list(dict.fromkeys(list(prev)+list(groups)))[:40]:
    us=groups.get(k,[]);row=prev.get(k,{})
    if k in caps or any(0<float(u.get('expires_at') or 0)-now<=43200 for u in us):
     diagnostics.append({'sku':k[0],'grade':k[1],'old_price':row.get('price'),'cap':caps.get(k),'live':len(us),'expiring':sum(1 for u in us if 0<float(u.get('expires_at') or 0)-now<=43200),'written_price':written.get(k,{}).get('price')})
  return {'ok':True,'lines':len(out),'time_changes':changed[:12],'logged':nloss,'missing_median':norefs[:8],'reserved_loss':spent,'targets_applied':applied[:12],'targets_below_floor':rejected[:12],'time_diagnostics':diagnostics[:8]}
 except Exception as e:return {'ok':False,'error':str(e)[:250]}
