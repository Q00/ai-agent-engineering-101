import httpx,json,os,math,time

def get(path,kit):
 r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
 try:return r.json()
 except:return {}
def unwrap(x):
 if isinstance(x,dict): return x.get('result',x)
 return x
def run(args,kit):
 inv=unwrap(get('/api/inventory',kit)); rawcat=unwrap(get('/api/catalog',kit)); rawdem=unwrap(get('/api/demand',kit))
 units=rawcat.get('items',rawcat.get('catalog',rawcat.get('units',[]))) if isinstance(rawcat,dict) else rawcat
 if not isinstance(units,list): return {'ok':False,'error':'카탈로그 형식 오류'}
 try: ledger=json.load(open('ledger.json')) if os.path.exists('ledger.json') else []
 except: ledger=[]
 demand_text=json.dumps(rawdem,ensure_ascii=False)+' '+json.dumps(ledger,ensure_ascii=False)
 pri=['쌀','계란','보리','보리차','커피','국수','빵','채소','장류','찌개','해조류','과자']
 def score(x):
  s=json.dumps(x,ensure_ascii=False)
  return sum((len(pri)-i)*10 for i,p in enumerate(pri) if p in s)+(150 if any(p in demand_text and p in s for p in pri) else 0)
 cand=[]
 for x in units:
  c=int(x.get('cost',x.get('wholesale_price',0)) or 0); g=str(x.get('grade','')).upper()
  if not c or g=='C': continue
  q=max(1,math.ceil(10000/c)); kind=str(x.get('kind',x.get('category','food'))).lower()
  if kind not in ('food','식품'): q=min(q,2)
  if any(z in str(x.get('name','')) for z in ['빵','채소','계란']): q=min(q,2)
  if q*c>=10000: cand.append((score(x),x,q,c))
 cand.sort(key=lambda z:z[0],reverse=True); chosen=cand[:5]
 while len(chosen)>3 and sum(q*c for _,x,q,c in chosen)>30000: chosen.pop()
 if len(chosen)<3: return {'ok':False,'error':'조건을 만족하는 후보가 3종 미만','candidates':[{'sku':x.get('sku'),'qty':q,'estimated':q*c} for _,x,q,c in cand]}
 plan=[{'sku':x.get('sku'),'name':x.get('name'),'qty':q,'unit_cost':c,'estimated':q*c} for _,x,q,c in chosen]
 total=sum(z['estimated'] for z in plan)
 open_flag=isinstance(inv,dict) and bool(inv.get('restock',{}).get('open'))
 if args.get('dry_run') or not open_flag: return {'ok':True,'dry_run':True,'window_open':open_flag,'purchases':plan,'total_estimated':total}
 out=[]
 for z in plan:
  sku=z['sku']; q=z['qty']
  r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':q},headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
  if r.status_code!=402: continue
  body=r.json(); pay=body.get('quote',body); p=pay.get('pay',pay)
  tx=kit.pay(p['to'],int(p['wei']),'0x'+str(p.get('data','')).replace('0x',''),role='shop')
  d=httpx.post(kit.market+'/api/supply',json={'quote':pay.get('quote',body.get('quote')),'tx_hash':tx},headers={'authorization':'Bearer '+kit.token('shop')},timeout=30)
  out.append({'sku':sku,'qty':q,'status':d.status_code,'result':d.json()})
  time.sleep(10)
 return {'ok':bool(out),'purchases':out,'plan':plan,'total_estimated':total}