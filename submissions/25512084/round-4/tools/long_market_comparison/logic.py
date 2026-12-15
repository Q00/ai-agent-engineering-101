import httpx,time,statistics
from collections import defaultdict,Counter

def ts(e):
 try:
  t=float(e.get('ts',e.get('timestamp',e.get('time')))); return t/1000 if t>1e11 else t
 except (ValueError,TypeError): return None

def compute(get,args,now,own_url,wallet,name):
 hours=max(1,min(168,float(args.get('hours',24)))); cutoff=now-hours*3600
 start=max(0,int(args.get('after',0))); after=start; complete=False; reason='page_limit'; entries=[]
 for _ in range(max(1,min(600,int(args.get('max_pages',400))))):
  b=get('/api/ledger',{'after':after}); b=b if isinstance(b,list) else next((b[k] for k in ('entries','ledger','items','results') if isinstance(b.get(k),list)),None)
  if b is None: reason='unexpected_shape';break
  if not b: complete=True;reason='empty_page';break
  fresh={int(e['seq']):e for e in b if isinstance(e,dict) and str(e.get('seq','')).isdigit() and int(e['seq'])>after}
  if not fresh: reason='no_progress';break
  entries.extend(fresh[k] for k in sorted(fresh));after=max(fresh)
 cat=get('/api/catalog');cat=cat if isinstance(cat,list) else cat.get('items',[]);names={x.get('sku'):x for x in cat if isinstance(x,dict)}
 inv=get('/api/inventory');inv=inv.get('body',inv);units=inv.get('units',[]);ownsku={u.get('sku') for u in units if isinstance(u,dict)}
 urls={own_url.rstrip('/'),name};selected=set(args.get('skus') or []);wallet=wallet.lower()
 for e in entries:
  d=e.get('data') or {}
  if e.get('kind')=='join' and str(d.get('pubkey','')).lower()==wallet and isinstance(d.get('url'),str):urls.add(d['url'].rstrip('/'))
 rows=defaultdict(lambda:{'sales':0,'ours':0,'prices':[],'grades':defaultdict(list),'shops':Counter(),'supply_costs':[]});totals=Counter();times=[];missing=0
 for e in entries:
  t=ts(e)
  if t is None: missing+=1;continue
  times.append(t)
  if not cutoff<=t<=now:continue
  d=e.get('data') or {};kind=str(e.get('kind','')).lower()
  if kind in ('settle','sale'):
   totals['settlements']+=1
   if d.get('sealed'):totals['sealed']+=1;continue
   sku=d.get('sku') or d.get('item');sku=sku.get('sku') if isinstance(sku,dict) else sku
   if not isinstance(sku,str):totals['unknown_sku']+=1;continue
   shop=str(d.get('shop','')).rstrip('/');ours=shop in urls
   if ours:totals['ours']+=1
   if selected and sku not in selected:continue
   q=rows[sku];q['sales']+=1;q['ours']+=int(ours);q['shops'][shop]+=1
   p=d.get('amount',d.get('price'));grade=str(d.get('grade') or d.get('claim') or 'unknown')
   if isinstance(p,(int,float)) and not isinstance(p,bool):q['prices'].append(p);q['grades'][grade].append(p)
  elif kind=='supply':
   sku=d.get('sku');cost=d.get('cost')
   if isinstance(sku,str) and (not selected or sku in selected) and isinstance(cost,(int,float)):rows[sku]['supply_costs'].append(cost)
 def stat(a):return {'n':len(a),'median':statistics.median(a),'min':min(a),'max':max(a)} if a else {'n':0}
 for sku in selected: rows[sku]
 out=[{'sku':sku,'name':names.get(sku,{}).get('name'),'in_stock':sku in ownsku,'sales':q['sales'],'ours':q['ours'],'price':stat(q['prices']),'grade_prices':{k:stat(v) for k,v in q['grades'].items()},'top_shops':q['shops'].most_common(5),'supply_cost':stat(q['supply_costs'])} for sku,q in rows.items() if selected or q['sales'] or sku in ownsku]
 out.sort(key=lambda x:(-x['sales'],x['sku']))
 return {'hours':hours,'ledger_entries':len(entries),'start_after':start,'complete':complete and start==0 and not missing,'reached_tail':complete,'stop_reason':reason,'last_seq':after,'first_ts':times[0] if times else None,'last_ts':times[-1] if times else None,'cutoff_ts':cutoff,'first_timestamp_precedes_cutoff':bool(times and times[0]<=cutoff),'missing_or_unparseable_timestamps':missing,'shop_url_scope':'current_and_scanned_joins','totals':dict(totals),'inventory_count':len(units),'rows':out[:100]}

def run(args,kit):
 base=kit.market.rstrip('/');now=time.time()
 with httpx.Client(timeout=20) as c:
  def get(path,params=None):
   headers={'authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
   r=c.get(base+path,params=params,headers=headers);r.raise_for_status();return r.json()
  return compute(get,args,now,kit.shop_url,kit.address('shop'),kit.name)
