import httpx,time,statistics
from collections import defaultdict,Counter

def run(args,kit):
 hours=max(1,min(168,float(args.get('hours',24)))); now=time.time(); cutoff=now-hours*3600
 c=httpx.Client(timeout=25); base=kit.market.rstrip('/'); entries=[]; after=0; complete=True
 for page in range(250):
  r=c.get(base+'/api/ledger',params={'after':after});r.raise_for_status(); b=r.json(); b=b if isinstance(b,list) else next((b[k] for k in ('entries','ledger','items','results') if isinstance(b.get(k),list)),[])
  fresh=[e for e in b if isinstance(e,dict) and str(e.get('seq','')).isdigit() and int(e['seq'])>after]
  if not fresh: break
  entries.extend(fresh);after=max(int(e['seq']) for e in fresh)
  if len(b)<200:break
 else:complete=False
 r=c.get(base+'/api/catalog');r.raise_for_status();cat=r.json();cat=cat if isinstance(cat,list) else cat.get('items',[]); names={x.get('sku'):x for x in cat if isinstance(x,dict)}
 r=c.get(base+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});r.raise_for_status(); inv=r.json();inv=inv.get('body',inv); units=inv.get('units',[]); ownsku={u.get('sku') for u in units if isinstance(u,dict)}
 urls={kit.shop_url.rstrip('/'),kit.name}; wallet=kit.address('shop').lower()
 for e in entries:
  d=e.get('data') or {}
  if 'join' in str(e.get('kind','')).lower() and str(d.get('pubkey','')).lower()==wallet and isinstance(d.get('url'),str):urls.add(d['url'].rstrip('/'))
 rows=defaultdict(lambda:{'sales':0,'ours':0,'prices':[],'grades':defaultdict(list),'shops':Counter(),'supply_costs':[]}); totals=Counter(); samples=[]; missing_time=0
 for e in entries:
  d=e.get('data') or {}; kind=str(e.get('kind','')).lower(); t=e.get('ts',e.get('timestamp',e.get('time',0)))
  try:t=float(t);t=t/1000 if t>1e11 else t
  except:missing_time+=1;continue
  if t<cutoff:continue
  if 'settle' in kind or 'sale' in kind:
   totals['settlements']+=1
   if d.get('sealed'):totals['sealed']+=1;continue
   sku=d.get('sku') or d.get('item');sku=sku.get('sku') if isinstance(sku,dict) else sku
   if not isinstance(sku,str):totals['unknown_sku']+=1;continue
   q=rows[sku];q['sales']+=1;shop=str(d.get('shop','')).rstrip('/');q['shops'][shop]+=1
   if shop in urls:q['ours']+=1;totals['ours']+=1
   p=d.get('amount',d.get('price'));grade=str(d.get('grade') or d.get('claim') or 'unknown')
   if isinstance(p,(int,float)):q['prices'].append(p);q['grades'][grade].append(p)
   if len(samples)<2:samples.append(e)
  elif 'supply' in kind:
   sku=d.get('sku');cost=d.get('cost');
   if isinstance(sku,str) and isinstance(cost,(int,float)):rows[sku]['supply_costs'].append(cost)
 def stat(a):return {'n':len(a),'median':statistics.median(a),'min':min(a),'max':max(a)} if a else {'n':0}
 out=[]
 for sku,q in rows.items():
  if not q['sales'] and sku not in ownsku and '크리넥스' not in str(names.get(sku,{}).get('name','')):continue
  out.append({'sku':sku,'name':names.get(sku,{}).get('name'),'kind':names.get(sku,{}).get('kind'),'in_stock':sku in ownsku,'sales':q['sales'],'ours':q['ours'],'price':stat(q['prices']),'grade_prices':{k:stat(v) for k,v in q['grades'].items()},'top_shops':q['shops'].most_common(5),'supply_cost':stat(q['supply_costs'])})
 out.sort(key=lambda x:-x['sales'])
 return {'hours':hours,'ledger_entries':len(entries),'complete':complete,'last_seq':after,'missing_or_unparseable_timestamps':missing_time,'totals':dict(totals),'stock_skus':list(ownsku),'inventory_count':len(units),'own_urls':list(urls),'rows':out[:100],'settlement_samples':samples}
