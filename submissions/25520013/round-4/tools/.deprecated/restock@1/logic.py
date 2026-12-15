import os,json,time,httpx
BASE=['G08f8a849','G0467ce40','G2b27288a','G00b8acf0','G0746760c','Ge7c7a1f6','Gab7c8b3d','G159be1f8','G02f9f99c','G6e208aec','G5e1cf31d','G3c4127d8']
ORDER=['Gab7c8b3d','G0746760c','G08f8a849','G159be1f8','G02f9f99c','G6e208aec','G5e1cf31d','G3c4127d8','G0467ce40','G2b27288a','G00b8acf0','Ge7c7a1f6']
def run(a,kit):
 B=kit.market; fx=a.get('fixture',{}); dry=a.get('dry',False); ah={'authorization':'Bearer '+kit.token('shop')}
 r=fx.get('restock') or httpx.get(B+'/api/restock',timeout=20).json(); waited=0
 if not r.get('open'):
  left=max(0,float(r.get('opens_at',time.time()))-time.time())
  if left>45:return {'waited':0,'opens_at':r.get('opens_at'),'plan':[],'log':[]}
  time.sleep(left+3); waited=left+3
  r=fx.get('after',{'open':True}) if fx else httpx.get(B+'/api/restock',timeout=20).json()
 inv=fx.get('inventory') or httpx.get(B+'/api/inventory',headers=ah,timeout=20).json()
 have={}
 for u in inv.get('units',[]):have[u['sku']]=have.get(u['sku'],0)+1
 trend=fx['trend'] if 'trend' in fx else (json.load(open('data/trend.json')) if os.path.exists('data/trend.json') else {})
 top={x['sku']:x for x in trend.get('top',[])}; hot=[x['sku'] for x in trend.get('top',[])[:4]]; targets=[]
 for s in ORDER+BASE:
  if s not in targets:targets.append(s)
 for x in trend.get('top',[])[:5]:
  if x['sku'] not in BASE:targets.append(x['sku'])
 plan=[]
 for s in targets:
  if s in BASE:n=5 if s in hot else 3
  else:
   x=top.get(s,{})
   if x.get('shelf_hours',0)<72 and x.get('sales_6h',0)<20:continue
   n=2 if x.get('shelf_hours',0)>=72 else 1
  q=max(0,n-have.get(s,0))
  if q:plan.append({'sku':s,'qty':q,'has_auth':True})
 if dry:return {'waited':waited,'plan':plan,'log':[]}
 spent=0;cap=float(inv.get('balance',0))*.25;log=[]
 def quote(sku, qty):
  for _ in range(4):
   z=httpx.post(B+'/api/supply',json={'sku':sku,'qty':qty},headers=ah,timeout=20)
   if z.status_code!=429:return z
   time.sleep(float(z.json().get('wait',10))+0.5)
  return z
 for p in plan:
  z=quote(p['sku'],p['qty'])
  if z.status_code!=402:log.append({'sku':p['sku'],'code':z.status_code,'body':z.text[:200]});continue
  d=z.json(); total=d['total']
  if spent+total>cap:log.append({'sku':p['sku'],'skip':'25%'});continue
  tx=kit.pay(d['pay']['to'],d['pay']['wei'],d['pay'].get('data','0x'),'shop')
  c=httpx.post(B+'/api/supply',json={'quote':d['quote'],'tx_hash':tx},headers=ah,timeout=20)
  log.append({'sku':p['sku'],'bought':p['qty'],'code':c.status_code});spent+=total
 out={'waited':waited,'plan':plan,'log':log}; os.makedirs('data',exist_ok=True); json.dump(out,open('data/restock.json','w')); return out
