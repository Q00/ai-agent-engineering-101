import json,time,statistics,math,httpx,datetime
def ts(v):
 if isinstance(v,(int,float)): return v
 try:return datetime.datetime.fromisoformat(v.replace('Z','+00:00')).timestamp()
 except:return 0
def run(args,kit):
 try: LIM=json.load(open('limits.json'))
 except Exception: LIM={}
 now=time.time(); start=1796218800
 if not args.get('dry_run'): json.dump({'start':start},open('appliance_start.json','w'))
 with httpx.Client(timeout=30,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
  def get(p,pa=None):
   r=c.get(kit.market+p,params=pa);r.raise_for_status();return r.json()
  cat={x['sku']:x for x in get('/api/catalog')}; inv=get('/api/inventory'); entries=get('/api/ledger',{'after':-500})
  for _ in range(60):
   if not entries or ts(entries[0].get('ts'))<now-172800: break
   first=entries[0]['seq']; more=[e for e in get('/api/ledger',{'after':max(0,first-501)}) if e['seq']<first]
   if not more: break
   entries=more+entries
 sales={}; full={}
 for e in entries:
  d=e.get('data',{}); sku=d.get('sku') or d.get('item'); p=d.get('price') or d.get('amount'); t=ts(e.get('ts'))
  if e.get('kind')=='settle' and sku and isinstance(p,(int,float)):
   full.setdefault(sku,[]).append(p)
   if now-172800<=t<=now:sales.setdefault(sku,[]).append((t,p,d.get('grade')))
 out={};dbg={};adbg={}
 for u in inv['units']:
  sku=u['sku']; x=cat.get(sku)
  if not x:continue
  rows=sales.get(sku,[]); same=[p for t,p,g in rows if g==u.get('grade') and now-t<=86400]
  if not same:same=[p for t,p,g in rows if g==u.get('grade')]
  fallback=[p for t,p,g in rows if now-t<=86400] or [p for t,p,g in rows]
  base=statistics.median(same or fallback) if same or fallback else x['list_price']*.7
  grain=x['category']=='식품>시리얼/곡물/콩류>곡물'; appliance=x.get('kind')=='goods'; cost=u['cost']
  if grain: target=min(same)-100 if same else (min(fallback)-100 if fallback else base*.96); p=max(math.floor(target/100)*100,math.ceil((cost*float((LIM.get('margin_sku') or {}).get(sku,LIM.get('margin',1.05)))+210)/.99))
  elif appliance: factor=1.03 if now<start else max(0,1-.1*int((now-start)//43200)); factor=float(LIM['goods_factor']) if 'goods_factor' in LIM else min(factor,float(LIM.get('goods_clear_factor',1))); p=max(211,math.ceil((cost*factor+210)/.99))
  else:p=max(math.floor(base*.9),211)
  row=out.setdefault(sku,{'price':p,'updated':int(now),'grain':grain,'by_grade':{},'units':[]}); g=str(u.get('grade')); old=row['by_grade'].get(g)
  if not old or p<old['price']:row['by_grade'][g]={'price':p,'base':base,'unit':u.get('unit')}
  row['price']=min(v['price'] for v in row['by_grade'].values()); row['base']=base; row['units'].append({'unit':u.get('unit'),'cost':cost,'price':p,'grade':u.get('grade')})
  if grain:dbg.setdefault(sku,[]).append({'cost':cost,'price':p,'base':base,'grade':u.get('grade')})
  if appliance:adbg.setdefault(sku,[]).append({'name':u.get('name'),'cost':cost,'price':p,'grade':u.get('grade')})
 ref={}
 for sku,rows in sales.items():
  x=cat.get(sku)
  if not x or x.get('category')!='식품>시리얼/곡물/콩류>곡물':continue
  r={}
  for g in ('A','B','C'):
   v=[p for t,p,gg in rows if gg==g and now-t<=86400] or [p for t,p,gg in rows if gg==g]
   if v:r[g]=statistics.median(v)
  v=[p for t,p,gg in rows if now-t<=86400] or [p for t,p,gg in rows]
  if v:r['all']=statistics.median(v)
  ref[sku]=r
 if not args.get('dry_run'):json.dump(out,open('prices.json','w'),ensure_ascii=False)
 if not args.get('dry_run'):json.dump({'updated':int(now),'ref':ref,'storage_due_with_next_lot':inv.get('storage_due_with_next_lot'),'balance':inv.get('balance')},open('market_ref.json','w'),ensure_ascii=False)
 return {'priced':len(out),'ledger_entries':len(entries),'appliance_start':start,'grain_debug':dbg,'appliance_debug':adbg}
