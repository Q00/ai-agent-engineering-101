import json,time,math,statistics,httpx,datetime

def stamp(x,d):
 try:
  v=float(x); return v/1000 if v>1e12 else v
 except:
  try:return datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp()
  except:return d

def calc_price(u,lp,es,nshops,now,min_profit=100):
 g=str(u.get('grade','')).upper(); cost=int(u['cost'])
 vals=[e['data']['amount'] for e in es if stamp(e.get('ts'),0)>=now-21600]
 gv=[e['data']['amount'] for e in es if str(e['data'].get('grade','')).upper()==g and stamp(e.get('ts'),0)>=now-21600]
 if not gv: gv=[e['data']['amount'] for e in es if str(e['data'].get('grade','')).upper()==g]
 med=statistics.median(gv) if len(gv)>=2 else (statistics.median(vals) if vals else lp)
 target=med*0.97 if (gv or vals) else lp
 exp=stamp(u.get('expires_at'),float('inf')); rem=exp-now
 clearance=0<rem<=86400
 recover_floor=math.ceil((cost+210)/.99)
 if clearance:
  if rem<=43200:
   floor=425; base_p=min(med,cost,lp); price=max(floor,min(lp,math.floor(base_p*0.65)))
  else:
   floor=recover_floor; base_p=min(med,lp); price=min(lp,max(floor,math.floor(base_p*0.75)))
 else:
  floor=math.ceil((cost+210+min_profit)/.99); price=min(lp,max(floor,math.floor(target)))
 return floor,price,clearance

def run(args,kit):
 now=time.time(); h={'authorization':'Bearer '+kit.token('shop')}; base=kit.market
 def get(p,q=None):
  r=httpx.get(base+p,headers=h,params=q,timeout=20); r.raise_for_status(); return r.json()
 min_profit=int(args.get('min_profit',100))
 try:
  try:
   with open('prices.json',encoding='utf8') as f: old_prices=json.load(f)
  except Exception: old_prices=[]
  old_by_unit={str(x.get('unit')):int(x['가격']) for x in old_prices if x.get('unit') is not None and isinstance(x.get('가격'),(int,float))}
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
  out=[]; changed=0; kept=0
  for u in units:
   sku=u['sku']; g=str(u.get('grade','')).upper(); cost=int(u['cost']); lp=int(cat[sku]['list_price'])
   es=[e for e in ev if e.get('data',{}).get('sku')==sku and isinstance(e.get('data',{}).get('amount'),(int,float))]
   nshops=sum(1 for s in shops if str(s.get('url',s.get('shop',s.get('agent_url','')))).rstrip('/')!=kit.shop_url.rstrip('/') and (s.get('stock') or {}).get(sku,0)>0)
   floor,price,clearance=calc_price(u,lp,es,nshops,now,min_profit)
   old=old_by_unit.get(str(u.get('unit')))
   if not clearance and old is not None and price>=floor and old>0 and abs(price-old)/old < 0.03:
    price=old; kept+=1
   elif old is None or price!=old: changed+=1
   out.append({'unit':u.get('unit'),'sku':sku,'품목':u.get('name',''),'등급':g,'원가':cost,'하한':floor,'가격':price,'할인대상':clearance})
  with open('prices.json','w',encoding='utf8') as f: json.dump(out,f,ensure_ascii=False,indent=2)
  return {'ok':True,'count':len(out),'changed_units':changed,'kept_within_3pct':kept,'min_profit':min_profit,'clearance_count':sum(1 for x in out if x['할인대상']),'prices':[f"{x['sku']} {x['등급']} {x['가격']}{'(할인)' if x['할인대상'] else ''}" for x in out]}
 except Exception as e:return {'error':str(e)}