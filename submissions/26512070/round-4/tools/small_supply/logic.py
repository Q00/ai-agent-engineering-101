import json,os,time,statistics,sqlite3,httpx

def exception_safe(sku,units,median,now):
 if sku not in ('G0746760c','G3c4127d8') or not isinstance(units,list) or len(units)!=1:return False
 u=units[0]
 if not isinstance(u,dict) or u.get('grade')!='C' or type(u.get('cost'))!=int or type(u.get('expires_at')) not in (int,float):return False
 return type(median) in (int,float) and median>0 and 0<u['cost']<=median*0.7 and u['expires_at']>=now+3*86400
SKUS=['G159be1f8','G0746760c','G5c96ee78','G3c4127d8','G00b8acf0','G010b96aa','G7debc60c','G11a4a7fe','G62e663e3']
def safe(total,qty,goods,median,balance,stock,spent,committed,units,now):
 if not all(type(x) in (int,float) for x in [total,goods,median,balance,stock,spent,committed]) or type(qty)!=int or qty<1 or total<=0 or goods<=0:return False
 if goods/qty>4000 or total/qty>median or balance-total<4000000 or stock+goods>200000 or spent+total>200000 or committed+total>600000:return False
 if not isinstance(units,list) or len(units)!=qty:return False
 costs=[]
 for u in units:
  if not isinstance(u,dict):return False
  cost=u.get('cost')
  if type(cost)!=int or not 0<cost<=4000:return False
  costs.append(cost)
  exp=u.get('expires_at')
  if exp is not None and (type(exp) not in (int,float) or exp<now+86400):return False
  if u.get('grade') not in ('A','B','C',None):return False
 if sum(costs)!=goods:return False
 return True
def run(args,kit):
 if kit.testing:
  u=[{'cost':1980,'grade':'C','expires_at':200000} for _ in range(5)]
  def check(units,goods=9900,**kw):
   p=dict(total=10000,qty=5,goods=goods,median=3000,balance=5000000,stock=10000,spent=0,committed=50000,units=units,now=1000);p.update(kw);return safe(**p)
  bad=[dict(x) for x in u];bad[0]['cost']=4222
  missing=[dict(x) for x in u];del missing[0]['cost']
  boundary=[{'cost':4000,'grade':'C','expires_at':200000} for _ in range(5)]
  e={'cost':1900,'grade':'C','expires_at':300000}
  return {'safe':check(u),'balance':check(u,balance=4005000),'stock':check(u,stock=195000),'expired':check([dict(x,expires_at=1001) for x in u]),'limit':check(u,committed=595000),'over_unit':check(bad,goods=sum(x['cost'] for x in bad)),'missing':check(missing),'sum_mismatch':check(u,goods=9899),'boundary':check(boundary,goods=20000,total=20100,median=5000),'boolean':check([dict(u[0],cost=True)]+u[1:]),'exception_ok':exception_safe('G3c4127d8',[e],2755,1000),'exception_price':exception_safe('G3c4127d8',[dict(e,cost=2000)],2755,1000),'exception_expiry':exception_safe('G3c4127d8',[dict(e,expires_at=1001)],2755,1000),'exception_grade':exception_safe('G3c4127d8',[dict(e,grade='B')],2755,1000),'exception_missing_median':exception_safe('G3c4127d8',[e],None,1000),'exception_qty':exception_safe('G3c4127d8',[e,e],2755,1000),'exception_sku':exception_safe('G159be1f8',[e],2755,1000)}
 if args.get('mode')!='approved_20261217':return {'error':'확정 주문 없는 기본 매입은 금지; 승인 예외 모드만 지원'}
 os.makedirs('data',exist_ok=True)
 try:fd=os.open('data/supply.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
 except FileExistsError:return {'error':'매입 잠금 존재'}
 os.close(fd)
 try:
  path='data/supply_budget.json'
  if os.path.exists(path):
   with open(path,encoding='utf-8') as f:s=json.load(f)
  else:s={'committed':0,'pending':None,'purchases':[]}
  def save():
   with open(path+'.tmp','w',encoding='utf-8') as f:json.dump(s,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
   os.replace(path+'.tmp',path)
  if s.get('pending'):return {'error':'미확정 매입 지급 보류','pending':s['pending']}
  if s.get('approved_20261217_used'):return {'error':'승인된 일회성 선매입은 이미 사용됨'}
  now=time.time();last=0
  db=sqlite3.connect('file:data/intel.db?mode=ro',uri=True)
  try: medians={sku:median for sku,median in db.execute("SELECT sku,median FROM sku_prices WHERE grade='C' AND sku IN (?,?)",('G0746760c','G3c4127d8'))}
  finally: db.close()
  buyers={k:set() for k in SKUS}
  out=[];spent=0
  with httpx.Client(base_url=kit.market,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20) as c:
   inv=c.get('/api/inventory');inv.raise_for_status();i=inv.json()
   if not i.get('restock',{}).get('open'):return {'open':False,'restock':i.get('restock')}
   balance=i['balance'];stock=sum(x['cost'] for x in i['units']);counts={sku:sum(1 for x in i['units'] if x.get('sku')==sku) for sku in SKUS}
   chain=c.get('/api/chain');chain.raise_for_status();credit=int(chain.json()['credit_wei'])
   first=True
   for sku in ('G0746760c','G3c4127d8'):
    if sku not in medians or counts[sku]>=1:continue
    if not first:time.sleep(10.2)
    first=False
    qty=1;q=c.post('/api/supply',json={'sku':sku,'qty':qty})
    if q.status_code==429:
     out.append({'sku':sku,'status':429,'response':q.text});break
    if q.status_code!=402:
     out.append({'sku':sku,'status':q.status_code,'response':q.text});break
    v=q.json();total=v.get('total');goods=v.get('goods');units=v.get('units');median=medians[sku];pay=v.get('pay') or {}
    if not exception_safe(sku,units,median,time.time()) or not safe(total,qty,goods,median,balance,stock,spent,s['committed'],units,now) or not all(k in pay for k in ('to','wei','data')) or 'quote' not in v:
     out.append({'sku':sku,'skipped':True,'quote':v,'median':median,'distinct_buyers':len(buyers[sku])});continue
    if int(pay['wei'])!=total*credit:
     out.append({'sku':sku,'error':'금액 불일치'});break
    s['approved_20261217_used']=True;s['committed']+=total;s['pending']={'sku':sku,'qty':qty,'total':total,'quote':v['quote'],'phase':'before_pay','ts':int(time.time())};save()
    tx=kit.pay(pay['to'],int(pay['wei']),pay['data'],role='shop');s['pending']['tx_hash']=tx;s['pending']['phase']='paid';save();spent+=total
    r=c.post('/api/supply',json={'quote':v['quote'],'tx_hash':tx})
    try:body=r.json()
    except Exception:body={'raw':r.text}
    if r.status_code!=200 or not isinstance(body.get('units'),list) or len(body['units'])!=qty:return {'error':'매입 확정 불명: 지급 보류','pending':s['pending'],'response':body,'results':out}
    s['purchases'].append({'sku':sku,'total':total,'tx_hash':tx,'response':body});s['pending']=None;save();balance-=total;stock+=goods;counts[sku]+=qty
    out.append({'sku':sku,'qty':qty,'total':total,'median':median,'distinct_buyers':len(buyers[sku]),'tx_hash':tx,'units':body['units']})
  return {'open':True,'spent':spent,'committed':s['committed'],'stock_cost':stock,'ledger_seq':last,'results':out}
 finally:os.unlink('data/supply.lock')