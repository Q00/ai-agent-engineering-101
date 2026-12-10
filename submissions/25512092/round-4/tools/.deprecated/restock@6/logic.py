import httpx,json,os,math,time

def get(path,kit):
 r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
 try:return r.json()
 except:return {}
def unwrap(x): return x.get('result',x) if isinstance(x,dict) else x
def run(args,kit):
 inv=unwrap(get('/api/inventory',kit)); cat=unwrap(get('/api/catalog',kit)); dem=unwrap(get('/api/demand',kit))
 units=cat.get('items',cat.get('catalog',cat.get('units',[]))) if isinstance(cat,dict) else cat
 if not isinstance(units,list): return {'ok':False,'error':'카탈로그 형식 오류'}
 text=json.dumps(dem,ensure_ascii=False)+' '+json.dumps(unwrap(inv),ensure_ascii=False)
 pri=['쌀','계란','보리','보리차','커피','국수','빵','채소','장류','찌개','해조류','과자']
 def score(x):
  s=json.dumps(x,ensure_ascii=False); return sum((len(pri)-i)*10 for i,p in enumerate(pri) if p in s)+(150 if any(p in text and p in s for p in pri) else 0)
 cand=[]
 for x in units:
  c=int(x.get('cost',x.get('wholesale_price',x.get('list_price',0))) or 0); g=str(x.get('grade','')).upper()
  if not c or g=='C': continue
  q=max(1,math.ceil(10000/c)); s=json.dumps(x,ensure_ascii=False)
  if any(z in s for z in ['빵','채소','계란','신선']): q=min(q,2)
  if q*c>=10000: cand.append((score(x),x,q,c))
 cand.sort(key=lambda z:z[0],reverse=True); chosen=cand[:5]
 while len(chosen)>3 and sum(q*c for _,x,q,c in chosen)>30000: chosen.pop()
 plan=[{'sku':x.get('sku'),'name':x.get('name'),'qty':q,'unit_estimate':c,'estimated':q*c} for _,x,q,c in chosen]
 if len(plan)<3:return {'ok':False,'error':'조건을 만족하는 후보가 3종 미만','candidates':plan}
 total=sum(z['estimated'] for z in plan); open_flag=bool(isinstance(inv,dict) and inv.get('restock',{}).get('open'))
 if args.get('dry_run') or not open_flag:return {'ok':True,'dry_run':True,'window_open':open_flag,'purchases':plan,'total_estimated':total}
 out=[]
 for z in plan:
  r=httpx.post(kit.market+'/api/supply',json={'sku':z['sku'],'qty':z['qty']},headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
  if r.status_code!=402:continue
  b=r.json(); pay=b.get('quote',b); p=pay.get('pay',pay)
  tx=kit.pay(p['to'],int(p['wei']),'0x'+str(p.get('data','')).replace('0x',''),role='shop')
  d=httpx.post(kit.market+'/api/supply',json={'quote':pay.get('quote',b.get('quote')),'tx_hash':tx},headers={'authorization':'Bearer '+kit.token('shop')},timeout=30)
  out.append({'sku':z['sku'],'qty':z['qty'],'status':d.status_code,'result':d.json()}); time.sleep(10)
 return {'ok':bool(out),'purchases':out,'plan':plan,'total_estimated':total}