import time,json,statistics,math,httpx,os
FALLBACK={'G02f9f99c':6385,'G159be1f8':1940,'G35745411':1924,'G1f5bc355':4455,'G3c4127d8':3555}
def calculate(units,entries,now,sku=None,starts=None):
 starts=starts if starts is not None else {}; out=[]
 for u in units:
  exp=u.get('expires_at'); hours=(exp-now)/3600 if exp is not None else None
  if hours is not None and hours<=0:continue
  supplied=u.get('supplied_at'); age=max(0,(now-supplied)/3600) if isinstance(supplied,(int,float)) else 0
  if not (u.get('grade')=='C' or (hours is not None and hours<24) or age>=24):continue
  key=str(u.get('unit')); first=starts.get(key)
  if not isinstance(first,(int,float)):
   candidates=[now]
   if age>=24:candidates.append(supplied+86400)
   if hours is not None and hours<24:candidates.append(exp-86400)
   first=min(candidates); starts[key]=first
  if sku and u.get('sku')!=sku:continue
  vals=[]
  for e in entries:
   d=e.get('data') or {}; p=d.get('amount')
   if e.get('kind')=='settle' and e.get('ts',0)>=now-21600 and (d.get('sku') or d.get('item'))==u.get('sku') and d.get('grade')==u.get('grade') and isinstance(p,(int,float)) and p>0:vals.append(p)
  base=statistics.median(vals) if vals else (FALLBACK.get(u.get('sku')) if u.get('grade')=='C' else None)
  cuts=max(0,math.floor((now-first)/21600)); price=max(1,math.floor((base-1)*(.4 if hours is not None and hours<12 else 1)*(.9**cuts))) if base else None
  out.append({'unit':u.get('unit'),'sku':u.get('sku'),'name':u.get('name'),'grade':u.get('grade'),'hours':round(hours,2) if hours is not None else None,'held_hours':round(age,2),'price':price,'median':base,'median_source':'6h' if vals else ('historical_2026-12-01' if base else 'unavailable'),'six_hour_cuts':cuts,'clearance_since':first,'cost':u.get('cost')})
 return sorted(out,key=lambda x:(x['hours'] if x['hours'] is not None else float('inf'),x['unit'] or ''))
def run(args,kit):
 now=time.time(); h={'authorization':'Bearer '+kit.token('shop')}
 r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15);r.raise_for_status(); units=r.json().get('units',[])
 try:
  with open('shop_front_cache.json',encoding='utf-8') as f:cache=json.load(f)
 except (OSError,ValueError):cache={}
 entries=cache.get('entries',[])
 if now-cache.get('at',0)>=300:
  entries=[];after=-2000
  with httpx.Client(timeout=8,headers=h) as c:
   while True:
    r=c.get(kit.market+'/api/ledger',params={'after':after});r.raise_for_status(); page=r.json()
    if not isinstance(page,list):raise ValueError('unexpected ledger format')
    entries.extend(page)
    if len(page)<500:break
    new=page[-1]['seq']
    if new==after:raise ValueError('ledger stalled')
    after=new
  entries=[e for e in entries if e.get('ts',0)>=now-21600]
  with open('shop_front_cache.json','w',encoding='utf-8') as f:json.dump({'at':now,'entries':entries},f,ensure_ascii=False)
 try:
  with open('clearance_since.json',encoding='utf-8') as f:starts=json.load(f)
 except (OSError,ValueError):starts={}
 items=calculate(units,entries,now,args.get('sku'),starts)
 with open('clearance_since.json.tmp','w',encoding='utf-8') as f:json.dump(starts,f,ensure_ascii=False)
 os.replace('clearance_since.json.tmp','clearance_since.json')
 return {'at':now,'items':items}
