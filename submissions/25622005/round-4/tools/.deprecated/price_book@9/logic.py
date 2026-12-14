import json,time,math,statistics,datetime,httpx

def stamp(x,default):
 try:
  v=float(x); return v/1000 if v>1e12 else v
 except:
  try: return datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp()
  except: return default

def run(args,kit):
 now=time.time(); h={'authorization':'Bearer '+kit.token('shop')}; base=kit.market
 try:
  try:
   with open('owner_policy.json',encoding='utf8') as f: p=json.load(f)
   profit=max(0,int(p.get('minimum_profit',p.get('min_profit',300))))
  except: profit=300
  def get(path,params=None):
   r=httpx.get(base+path,headers=h,params=params,timeout=20); r.raise_for_status(); return r.json()
  units=get('/api/inventory')['units']; catalog=get('/api/catalog'); shops=get('/api/shops')
  if isinstance(catalog,dict): catalog=catalog.get('items',catalog.get('catalog',[]))
  if isinstance(shops,dict): shops=shops.get('shops',[])
  cat={x['sku']:x for x in catalog}; events=[]; after=0
  for _ in range(1000):
   batch=get('/api/ledger',{'after':after})
   if isinstance(batch,dict): batch=batch.get('events',batch.get('ledger',batch.get('entries',[])))
   if not batch: break
   events.extend(x for x in batch if x.get('kind')=='settle' and stamp(x.get('ts'),0)>=now-86400)
   n=max(int(x.get('seq',0)) for x in batch)
   if n<=after: break
   after=n
  out=[]; conflicts=[]
  for u in units:
   sku=u['sku']; grade=str(u['grade']).upper(); cost=int(u['cost']); lp=int(cat[sku]['list_price']); floor=math.ceil((cost+420+profit)/.99)
   es=[e for e in events if e.get('data',{}).get('sku')==sku and isinstance(e['data'].get('amount'),(int,float)) and e['data']['amount']>0]
   recent=[e for e in es if stamp(e.get('ts'),0)>=now-10800]; vals=[e['data']['amount'] for e in recent]; gv=[e['data']['amount'] for e in recent if str(e['data'].get('grade','')).upper()==grade]
   competitors=sum(1 for s in shops if str(s.get('url',s.get('shop',s.get('agent_url','')))).rstrip('/')!=kit.shop_url.rstrip('/') and (s.get('stock') or {}).get(sku,0)>0)
   regular=(bool(es) and sum(e['data']['amount']>=lp*.9 for e in es)/len(es)>=.3) or competitors<=5
   med=statistics.median(gv) if len(gv)>=3 else (statistics.median(vals) if vals else None)
   target=lp if regular or med is None else med*(1 if len(gv)>=3 else {'A':1.05,'B':1,'C':.85}.get(grade,1))
   age=max(0,(now-stamp(u.get('supplied_at'),now))/3600)
   if age>=4: target*=.95**(1+int((age-4)//2))
   if floor>lp: conflicts.append({'unit':u.get('unit'),'floor':floor,'list_price':lp})
   price=min(lp,max(floor,math.ceil(target)))
   expiry=stamp(u.get('expires_at'),float('inf'))
   if 0<expiry-now<10800: price=min(price,math.ceil(cost*.7))
   out.append({'unit':u.get('unit'),'sku':sku,'품목':u.get('name',''),'등급':grade,'원가':cost,'하한':floor,'중간값':med,'표본 수':len(gv) if len(gv)>=3 else len(vals),'정가판매':bool(regular),'가격':price})
  with open('prices.json','w',encoding='utf8') as f: json.dump(out,f,ensure_ascii=False,indent=2)
  return {'ok':True,'count':len(out),'prices':[f"{x['sku']} {x['등급']} {x['가격']}" for x in out], 'conflicts':conflicts}
 except Exception as e: return {'error':str(e)}