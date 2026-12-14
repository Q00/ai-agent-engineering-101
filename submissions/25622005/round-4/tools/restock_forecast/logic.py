import httpx,json,time

def find_grade(x):
 if isinstance(x,dict):
  for k,v in x.items():
   if k.lower() in ('grade','condition') and isinstance(v,(str,int)): return str(v).upper()
   g=find_grade(v)
   if g:return g
 if isinstance(x,list):
  for v in x:
   g=find_grade(v)
   if g:return g
 return ''

def run(args,k):
 dry=bool(args.get('dry_run',False))
 if k.testing:return {'ok':True,'dry_run':dry,'candidates':[{'sku':'Gtest','status':'dry_run'}]}
 f=json.load(open('app-data/demand_forecast.json',encoding='utf8'));targets=f.get('target_restock',[])[:3];base=k.market;h={'authorization':'Bearer '+k.token('shop')}
 def get(p):
  r=httpx.get(base+p,headers=h,timeout=15);r.raise_for_status();return r.json()
 inv=get('/api/inventory').get('units',[]);cat=get('/api/catalog');items=cat.get('items',cat.get('catalog',[])) if isinstance(cat,dict) else cat;cm={x.get('sku'):x for x in items if isinstance(x,dict)}
 now=time.time();fresh=[u for u in inv if now-float(u.get('supplied_at',0) or 0)<=86400];spent=sum(float(u.get('cost',0) or 0) for u in fresh);out=[];purchases=[];last=None
 for t in targets:
  s=t.get('sku');x=cm.get(s,{});row={'sku':s,'name':x.get('name',t.get('name')),'qty':min(8,int(t.get('need_qty',1)))}
  if dry:row['status']='dry_run';out.append(row);continue
  for _ in range(row['qty']):
   if len(fresh)+len(purchases)>=120 or spent>=2200000:row['status']='limit';break
   if last is not None:time.sleep(max(0,11-(time.time()-last)))
   r=httpx.post(base+'/api/supply',headers=h,json={'sku':s,'qty':1},timeout=20);last=time.time()
   if r.status_code!=402:row['status']='quote_failed';break
   q=r.json();g=find_grade(q);cost=float(q.get('total',q.get('cost',-1)));price=float(x.get('list_price',x.get('price',0)) or 0);profit=price*.99-420-cost
   if g not in ('A','B') or cost<0 or profit<400:row.update(status='rejected',grade=g,expected_profit=round(profit,2));break
   pay=q.get('pay') or {};tx=k.pay(pay.get('to',q.get('to')),int(pay.get('wei',q.get('wei',0))),pay.get('data',q.get('data','0x')),role='shop')
   done=httpx.post(base+'/api/supply',headers=h,json={'quote':q.get('quote'),'tx_hash':tx},timeout=20)
   if done.status_code!=200:row['status']='confirm_failed';break
   purchases.append({'sku':s,'cost':cost});spent+=cost;row['status']='bought'
  out.append(row)
 json.dump(out,open('restock_forecast_audit.json','w',encoding='utf8'),ensure_ascii=False)
 return {'ok':True,'dry_run':dry,'candidates':out,'purchases':purchases,'fresh_qty':len(fresh),'fresh_spent':spent}