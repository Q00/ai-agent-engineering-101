import httpx,json,time,os
BOOK='data/book.jsonl'

def log(rec):
 rec['ts']=int(time.time()); rec['type']='supply'
 os.makedirs('data',exist_ok=True)
 with open(BOOK,'a',encoding='utf-8') as f:f.write(json.dumps(rec,ensure_ascii=False)+'\n')

def find(o,keys):
 if isinstance(o,dict):
  for k in keys:
   if k in o:return o[k]
  for v in o.values():
   x=find(v,keys)
   if x is not None:return x
 elif isinstance(o,list):
  for v in o:
   x=find(v,keys)
   if x is not None:return x
 return None

def gate(to,market,credits,qty,item,spent,stock,plan):
 if not to or not market or str(to).lower()!=str(market).lower():return 'a: 수신자가 market_address와 다릅니다'
 if credits>qty*item['max_unit_cost']:return 'b: 단가 한도 초과'
 if spent+credits>plan['max_total_credits']:return 'c: 실행 누계 한도 초과'
 if stock+spent+credits>plan['max_stock_cost']:return 'd: 재고 원가 한도 초과'
 return None

def selftest():
 plan={'max_total_credits':1000,'max_stock_cost':5000}; item={'max_unit_cost':100}; m='0xabc'
 return {'ok':gate(m,m,150,2,item,0,0,plan),'a':gate('0xdef',m,150,2,item,0,0,plan),'b':gate(m,m,250,2,item,0,0,plan),'c':gate(m,m,150,2,item,900,0,plan),'d':gate(m,m,150,2,item,0,4900,plan)}

def wait429(q):
 try:return min(12,max(0,float(q.json().get('wait',0)))+0.5)
 except:return 0.5

def run(args,kit):
 if kit.testing and args.get('selftest'):return selftest()
 if kit.testing and args.get('test_wait'):
  class Q:
   def json(self):return {'wait':args['test_wait']}
  return {'wait':wait429(Q())}
 base=kit.market.rstrip('/'); h={'authorization':'Bearer '+kit.token('shop')}
 try:
  plan=json.load(open('data/buy_plan.json',encoding='utf-8'))
  if time.time()>=float(plan['generated_at'])+float(plan['valid_seconds']):
   return {'ok':False,'bought':[],'reason':'buy_plan 만료'}
 except Exception as e:
  return {'ok':False,'bought':[],'reason':'buy_plan 없음 또는 오류: '+str(e)}
 inv=httpx.get(base+'/api/inventory',headers=h,timeout=20).json()
 rs=inv.get('restock',{})
 if not rs.get('open'):return {'ok':False,'bought':[],'reason':'창 닫힘','opens_at':rs.get('opens_at')}
 owned={u['sku'] for u in inv.get('units',[])}; stock=sum(u.get('cost',0) for u in inv.get('units',[]))
 ch=httpx.get(base+'/api/chain',headers=h,timeout=20).json()
 market=find(ch,['market_address']); cw=find(ch,['credit_wei'])
 try:cw=int(cw)
 except:return {'ok':False,'bought':[],'reason':'credit_wei 확인 실패'}
 start=time.time(); spent=0; res=[]; requested=False
 for n,item in enumerate(plan.get('items',[])):
  if requested:
   if not kit.testing:time.sleep(float(plan.get('gap_seconds',0)))
   requested=False
  if time.time()-start>150 or time.time()>=float(rs.get('closes_at',0)):
   res.append({'stop':'시간 또는 창 종료'}); break
  sku=item['sku']; qty=int(item['qty'])
  if sku in owned and not item.get('top_up'):
   r={'sku':sku,'skipped':'이미 보유'}; res.append(r); log(r); continue
  try:
   requested=True
   q=httpx.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=20)
   if q.status_code==429:
    delay=wait429(q)
    if not kit.testing:time.sleep(delay)
    if time.time()-start>150 or time.time()>=float(rs.get('closes_at',0)):
     r={'sku':sku,'skipped':'견적 실패 429','body':q.text[:200]}; res.append(r); log(r); break
    q=httpx.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=20)
   if q.status_code!=402:
    r={'sku':sku,'skipped':'견적 실패 %s'%q.status_code,'body':q.text[:200]}; res.append(r); log(r); continue
   qb=q.json(); p=qb.get('pay',{}); wei=int(p['wei']); to=p.get('to'); data=p.get('data','0x')
   exp=find(qb,['expires_at','valid_until','expires'])
   if exp is not None:
    exp=float(exp); exp=exp/1000 if exp>1e11 else exp
    if time.time()>=exp:
     r={'sku':sku,'skipped':'견적 만료'}; res.append(r); log(r); continue
   credits=wei/cw
   why=gate(to,market,credits,qty,item,spent,stock,plan)
   if why:
    r={'sku':sku,'skipped':why,'credits':credits}; res.append(r); log(r); continue
   tx=kit.pay(to,wei,data,role='shop')
  except Exception as e:
   r={'sku':sku,'skipped':'오류: '+str(e)[:200]}; res.append(r); log(r); continue
  spent+=credits; ok=False; last=None
  for i in range(3):
   try:
    z=httpx.post(base+'/api/supply',headers=h,json={'quote':qb.get('quote'),'tx_hash':tx},timeout=20); last=z.text[:200]
    if z.status_code<300:ok=True;break
   except Exception as e:last=str(e)[:200]
   time.sleep(1)
  if not ok:
   r={'sku':sku,'status':'paid_unconfirmed','tx_hash':tx,'quote':qb.get('quote'),'credits':credits,'last':last}; res.append(r); log(r)
   return {'ok':False,'stopped':'paid_unconfirmed','spent':spent,'results':res}
  r={'sku':sku,'qty':qty,'status':'bought','tx_hash':tx,'credits':credits}; res.append(r); log(r)
 return {'ok':True,'spent':spent,'results':res}
