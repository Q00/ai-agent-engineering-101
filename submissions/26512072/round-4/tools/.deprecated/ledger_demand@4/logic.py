import httpx,collections,time,statistics

def run(args,kit):
 rows=[]; after=0
 with httpx.Client(timeout=20) as c:
  for _ in range(200):
   r=c.get(kit.market+'/api/ledger',params={'after':after}); r.raise_for_status(); page=r.json()
   if not isinstance(page,list) or not page: break
   rows.extend(page); n=page[-1].get('seq',after)
   if n<=after: break
   after=n
   if len(page)<500: break
 cutoff=time.time()-float(args.get('hours',3))*3600; c=collections.Counter(); prices=collections.defaultdict(list); names={}; own=[]
 for a in rows:
  if a.get('kind')!='settle' or a.get('ts',0)<cutoff: continue
  d=a.get('data',{}); sku=d.get('sku'); shop=str(d.get('shop') or '').rstrip('/')
  if shop in (kit.name,str(kit.shop_url).rstrip('/')): own.append(d)
  if sku: c[sku]+=1; names[sku]=d.get('name'); prices[sku].append(d.get('amount'))
 return {'last_seq':after,'rows':len(rows),'hours':args.get('hours',3),'own':own,'top':[{'sku':s,'name':names[s],'count':n,'median_price':statistics.median([p for p in prices[s] if isinstance(p,(int,float))]) if any(isinstance(p,(int,float)) for p in prices[s]) else None} for s,n in c.most_common(35)]}
