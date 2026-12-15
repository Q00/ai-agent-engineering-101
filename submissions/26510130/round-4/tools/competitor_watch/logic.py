import time,json,statistics,collections,httpx

def summarize(entries,units,now):
 groups=collections.defaultdict(lambda:collections.defaultdict(list)); names={}; sealed=0
 for e in entries:
  if e.get('kind')!='settle' or e.get('ts',0)<now-21600:continue
  d=e.get('data') or {}; sku=d.get('sku') or d.get('item'); shop=d.get('shop'); p=d.get('amount')
  if not sku or not shop or not isinstance(p,(int,float)):
   sealed+=1;continue
  groups[sku][shop].append(d); names[sku]=d.get('name') or names.get(sku)
 stocks=collections.defaultdict(list)
 for u in units:
  exp=u.get('expires_at')
  if exp is None or exp>now:stocks[u.get('sku')].append(u)
 out={}
 for sku in set(groups)|set(stocks):
  sellers=[]
  for shop,ds in groups[sku].items():
   ws=[d['warranty_hours'] for d in ds if isinstance(d.get('warranty_hours'),(int,float))]
   sellers.append({'shop':shop,'deals':len(ds),'median_price':statistics.median(d['amount'] for d in ds),'median_warranty_hours':statistics.median(ws) if ws else None,'warranty_observations':len(ws)})
  sellers.sort(key=lambda x:(-x['deals'],x['shop']))
  us=stocks[sku];out[sku]={'name':names.get(sku) or next((u.get('name') for u in us if u.get('name')),None),'stock_count':len(us),'fresh_count':sum(1 for u in us if u.get('grade') in ('A','B') and (u.get('expires_at') is None or u['expires_at']>=now+86400)),'top_sellers':sellers[:5]}
 return out,sealed

def run(args,kit):
 now=time.time();h={'authorization':'Bearer '+kit.token('shop')};entries=[];after=-2000
 with httpx.Client(timeout=10,headers=h) as c:
  r=c.get(kit.market+'/api/inventory');r.raise_for_status();units=r.json().get('units',[])
  while True:
   r=c.get(kit.market+'/api/ledger',params={'after':after});r.raise_for_status();page=r.json()
   if not isinstance(page,list):raise ValueError('unexpected ledger format')
   entries.extend(page)
   if len(page)<500:break
   nxt=page[-1]['seq']
   if nxt==after:raise ValueError('ledger stalled')
   after=nxt
 data,sealed=summarize(entries,units,now)
 result={'at':now,'window_hours':6,'oldest_entry_ts':entries[0].get('ts') if entries else None,'window_complete':bool(entries and entries[0].get('ts',now)<=now-21600),'sealed_or_incomplete_settles':sealed,'skus':data}
 with open('competitors.json','w',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False)
 if args.get('sku'):return {k:v for k,v in result.items() if k!='skus'}|{'skus':{args['sku']:data.get(args['sku'])}}
 return result
