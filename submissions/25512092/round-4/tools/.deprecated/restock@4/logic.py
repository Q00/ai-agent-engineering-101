import httpx,json,os,math,time

def get(path,kit):
 r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); return r.json()
def run(args,kit):
 inv=get('/api/inventory',kit); ri=inv.get('result',inv)
 if not isinstance(ri,dict) or not ri.get('restock',{}).get('open'): return {'ok':False,'error':'공급 창이 닫혔습니다'}
 raw=get('/api/catalog',kit); cat=raw.get('result',raw) if isinstance(raw,dict) else raw
 if isinstance(cat,dict): units=cat.get('items',cat.get('catalog',cat.get('units',[])))
 else: units=cat
 if not isinstance(units,list): return {'ok':False,'error':'카탈로그 형식 오류'}
 try: rows=json.load(open('ledger.json')) if os.path.exists('ledger.json') else []
 except: rows=[]
 demand=' '.join(str(x) for x in rows if isinstance(x,dict) and not x.get('sold',False))
 pri=['쌀','계란','보리','보리차','커피','국수','빵','채소','장류','찌개','해조류','과자']
 def score(x):
  s=str(x.get('name',''))+str(x.get('category','')); return sum((len(pri)-i)*10 for i,p in enumerate(pri) if p in s)+(100 if any(p in demand and p in s for p in pri) else 0)
 cand=[]
 for x in units:
  c=int(x.get('cost',x.get('wholesale_price',0)) or 0); g=str(x.get('grade','')).upper()
  if not c or g=='C': continue
  q=max(1,math.ceil(10000/c)); k=str(x.get('kind','food')).lower()
  if k not in ('food','식품'): q=min(q,2)
  if any(z in str(x.get('name','')) for z in ['빵','채소']): q=min(q,2)
  if q*c>=10000: cand.append((score(x),x,q,c))
 cand.sort(key=lambda z:z[0],reverse=True); chosen=cand[:3]
 if len(chosen)<3: return {'ok':False,'error':'조건을 만족하는 후보가 3종 미만'}
 total=sum(q*c for _,x,q,c in chosen)
 if total>30000: return {'ok':False,'error':'총 예산 초과'}
 out=[]
 for _,x,q,c in chosen:
  sku=x.get('sku'); rawq=get('/api/supply/quote?sku='+str(sku)+'&qty='+str(q),kit); qt=rawq.get('result',rawq)
  if str(qt.get('grade','')).upper()=='C' or any(str(u.get('grade','')).upper()=='C' for u in qt.get('units',[])): continue
  r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':q},headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
  if r.status_code!=402: continue
  z=r.json(); pay=z.get('quote',z); p=pay.get('pay',pay); tx=kit.pay(p['to'],int(p['wei']),'0x'+str(p['data']).replace('0x',''),role='shop')
  d=httpx.post(kit.market+'/api/supply',json={'quote':pay.get('quote',z.get('quote')),'tx_hash':tx},headers={'authorization':'Bearer '+kit.token('shop')},timeout=30)
  out.append({'sku':sku,'qty':q,'status':d.status_code,'result':d.json()})
  time.sleep(10)
 return {'ok':bool(out),'purchases':out,'total_target':total}