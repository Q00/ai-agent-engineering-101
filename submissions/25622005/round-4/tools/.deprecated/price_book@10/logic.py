import json,time,math,statistics,datetime,httpx

def ts(x,default):
 try:
  v=float(x); return v/1000 if v>1e12 else v
 except:
  try: return datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp()
  except: return default

def run(args,kit):
 now=time.time(); h={'authorization':'Bearer '+kit.token('shop')}; base=kit.market
 try:
  try:
   p=json.load(open('owner_policy.json',encoding='utf8')); minimum=max(0,int(p.get('minimum_profit',p.get('min_profit',300))))
  except: minimum=300
  def get(path,params=None):
   r=httpx.get(base+path,headers=h,params=params,timeout=20); r.raise_for_status(); return r.json()
  inv=get('/api/inventory'); units=inv.get('units',[]) if isinstance(inv,dict) else inv
  catalog=get('/api/catalog'); catalog=catalog.get('items',catalog.get('catalog',[])) if isinstance(catalog,dict) else catalog
  shops=get('/api/shops'); shops=shops.get('shops',[]) if isinstance(shops,dict) else shops
  cat={x['sku']:x for x in catalog}; events=[]; after=0
  for _ in range(1000):
   b=get('/api/ledger',{'after':after}); b=b.get('events',b.get('ledger',b.get('entries',[]))) if isinstance(b,dict) else b
   if not b: break
   events += [e for e in b if e.get('kind')=='settle' and ts(e.get('ts'),0)>=now-86400]
   n=max(int(e.get('seq',0)) for e in b)
   if n<=after: break
   after=n
  rows=[]
  for u in units:
   sku=u['sku']; grade=str(u.get('grade','')).upper(); cost=int(u['cost']); lp=int(cat[sku]['list_price'])
   es=[e for e in events if e.get('data',{}).get('sku')==sku and isinstance(e.get('data',{}).get('amount'),(int,float)) and e['data']['amount']>0]
   recent=[e for e in es if ts(e.get('ts'),0)>=now-10800]; vals=[e['data']['amount'] for e in recent]
   gv=[e['data']['amount'] for e in recent if str(e['data'].get('grade','')).upper()==grade]
   competitors=sum(1 for s in shops if str(s.get('url',s.get('shop',s.get('agent_url','')))).rstrip('/')!=kit.shop_url.rstrip('/') and (s.get('stock') or {}).get(sku,0)>0)
   regular=(bool(es) and sum(e['data']['amount']>=lp*.9 for e in es)/len(es)>=.3) or competitors<=5
   med=statistics.median(gv) if len(gv)>=3 else (statistics.median(vals) if vals else None)
   target=lp if regular or med is None else med*(1 if len(gv)>=3 else {'A':1.05,'B':1,'C':.85}.get(grade,1))
   age=max(0,(now-ts(u.get('supplied_at'),now))/3600)
   if age>=4: target*=.95**(1+int((age-4)//2))
   floor=math.ceil((cost+420+minimum)/.99)
   price=min(lp,max(floor,math.ceil(target)))
   exp=ts(u.get('expires_at'),float('inf'))
   if 0<exp-now<10800: price=min(price,math.ceil(cost*.7))
   rows.append({'unit':u.get('unit'),'sku':sku,'품목':u.get('name',''),'등급':grade,'원가':cost,'하한':floor,'중간값':med,'표본 수':len(gv) if len(gv)>=3 else len(vals),'정가판매':bool(regular),'가격':price})
  with open('prices.json','w',encoding='utf8') as f: json.dump(rows,f,ensure_ascii=False,indent=2)
  return {'ok':True,'count':len(rows),'prices':[f"{r['sku']} {r['등급']} {r['가격']}" for r in rows]}
 except Exception as e: return {'error':str(e)}