import json,time,math,statistics,datetime,httpx,re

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
 try:
  minimum=300
  try:
   pol=json.load(open('owner_policy.json',encoding='utf8'))
   txt=json.dumps(pol,ensure_ascii=False)
   vals=re.findall(r'(?:순이익|profit)[^0-9]{0,30}(\d[\d,]*)',txt,re.I)
   if vals: minimum=max(minimum,max(int(v.replace(',','')) for v in vals))
   minimum=int(pol.get('minimum_profit',pol.get('min_profit',minimum))) if isinstance(pol,dict) else minimum
  except: pass
  iv=get('/api/inventory'); units=iv.get('units',[]) if isinstance(iv,dict) else iv
  c=get('/api/catalog'); c=c.get('items',c.get('catalog',[])) if isinstance(c,dict) else c; cat={x['sku']:x for x in c}
  sh=get('/api/shops'); sh=sh.get('shops',[]) if isinstance(sh,dict) else sh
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
   r=[e for e in es if stamp(e.get('ts'),0)>=now-10800]; vals=[e['data']['amount'] for e in r]; gv=[e['data']['amount'] for e in r if str(e['data'].get('grade','')).upper()==g]
   nshops=sum(1 for s in sh if str(s.get('url',s.get('shop',s.get('agent_url','')))).rstrip('/')!=kit.shop_url.rstrip('/') and (s.get('stock') or {}).get(sku,0)>0)
   regular=(bool(es) and sum(e['data']['amount']>=lp*.9 for e in es)/len(es)>=.3) or nshops<=5
   med=statistics.median(gv) if len(gv)>=3 else (statistics.median(vals) if vals else None)
   target=lp if regular or med is None else med*(1 if len(gv)>=3 else {'A':1.05,'B':1,'C':.85}.get(g,1))
   age=max(0,(now-stamp(u.get('supplied_at'),now))/3600)
   if age>=4: target*=.95**(1+int((age-4)//2))
   floor=math.ceil((cost+420+minimum)/.99); price=min(lp,max(floor,math.ceil(target)))
   exp=stamp(u.get('expires_at'),float('inf'))
   if 0<exp-now<10800: price=min(price,math.ceil(cost*.7))
   out.append({'unit':u.get('unit'),'sku':sku,'품목':u.get('name',''),'등급':g,'원가':cost,'하한':floor,'중간값':med,'표본 수':len(gv) if len(gv)>=3 else len(vals),'정가판매':bool(regular),'가격':price})
  with open('prices.json','w',encoding='utf8') as f: json.dump(out,f,ensure_ascii=False,indent=2)
  return {'ok':True,'count':len(out),'minimum_profit':minimum,'prices':[f"{x['sku']} {x['등급']} {x['가격']}" for x in out]}
 except Exception as e:return {'error':str(e)}