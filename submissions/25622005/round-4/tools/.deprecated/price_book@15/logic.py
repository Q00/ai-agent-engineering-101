import json,time,math,statistics,httpx,datetime

def stamp(x,d):
 try:
  v=float(x); return v/1000 if v>1e12 else v
 except:
  try:return datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp()
  except:return d

def run(args,kit):
 now=time.time(); h={'authorization':'Bearer '+kit.token('shop')}; base=kit.market
 def get(p,q=None):
  r=httpx.get(base+p,headers=h,params=q,timeout=20); r.raise_for_status(); return r.json()
 min_profit=int(args.get('min_profit',100))
 try:
  iv=get('/api/inventory'); units=iv.get('units',[]) if isinstance(iv,dict) else iv
  cc=get('/api/catalog'); cc=cc.get('items',cc.get('catalog',[])) if isinstance(cc,dict) else cc; cat={x['sku']:x for x in cc}
  ss=get('/api/shops'); shops=ss.get('shops',[]) if isinstance(ss,dict) else ss
  ev=[]; after=0
  for _ in range(100):
   z=get('/api/ledger',{'after':after}); z=z.get('events',z.get('ledger',z.get('entries',[]))) if isinstance(z,dict) else z
   if not z: break
   ev += [e for e in z if e.get('kind')=='settle' and stamp(e.get('ts'),0)>=now-86400]
   n=max([int(e.get('seq',0)) for e in z] or [after])
   if n<=after: break
   after=n
  out=[]
  for u in units:
   sku=u['sku']; g=str(u.get('grade','')).upper(); cost=int(u['cost']); lp=int(cat[sku]['list_price'])
   es=[e for e in ev if e.get('data',{}).get('sku')==sku and isinstance(e.get('data',{}).get('amount'),(int,float))]
   vals=[e['data']['amount'] for e in es if stamp(e.get('ts'),0)>=now-10800]; gv=[e['data']['amount'] for e in es if str(e['data'].get('grade','')).upper()==g]
   nshops=sum(1 for s in shops if str(s.get('url',s.get('shop',s.get('agent_url','')))).rstrip('/')!=kit.shop_url.rstrip('/') and (s.get('stock') or {}).get(sku,0)>0)
   med=statistics.median(gv) if len(gv)>=3 else (statistics.median(vals) if vals else lp)
   target=lp if (not es or nshops<=3) else med
   floor=math.ceil((cost+420+min_profit)/.99); price=min(lp,max(floor,math.floor(target)))
   exp=stamp(u.get('expires_at'),float('inf'))
   if 0<exp-now<10800: price=min(price,max(math.ceil(cost*.7),math.ceil((cost+420)/.99)))
   out.append({'unit':u.get('unit'),'sku':sku,'품목':u.get('name',''),'등급':g,'원가':cost,'하한':floor,'가격':price})
  with open('prices.json','w',encoding='utf8') as f: json.dump(out,f,ensure_ascii=False,indent=2)
  return {'ok':True,'count':len(out),'min_profit':min_profit,'prices':[f"{x['sku']} {x['등급']} {x['가격']}" for x in out]}
 except Exception as e:return {'error':str(e)}