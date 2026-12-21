import json,os,time,statistics,httpx
LIMITS={'G08f8a849':2,'Gab7c8b3d':2,'G159be1f8':2,'G0746760c':2,'G02f9f99c':1,'Ge7c7a1f6':1,'G5e1cf31d':1,'G180066f2':1,'G045659e8':1,'Ge0830546':1,'G00b8acf0':1}
def eligible(sku,qty,total,median,spent,committed):
 return sku in LIMITS and qty>0 and isinstance(total,int) and total>0 and median is not None and total/qty<=median and spent+total<=50000 and committed+total<=300000
def run(args,kit):
 if kit.testing:
  return {'safe':eligible('G08f8a849',1,100,100,0,0),'expensive':eligible('G08f8a849',1,101,100,0,0),'cap':eligible('G08f8a849',1,100,100,49950,0),'totalcap':eligible('G08f8a849',1,100,100,0,299950),'unknown':eligible('G08f8a849',1,100,None,0,0)}
 os.makedirs('data',exist_ok=True)
 try: fd=os.open('data/supply.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
 except FileExistsError:return {'error':'매입 잠금 존재: 확인 전 중단'}
 os.close(fd)
 try:
  path='data/supply_budget.json'
  if os.path.exists(path):
   with open(path,encoding='utf-8') as f:s=json.load(f)
  else:s={'committed':0,'pending':None,'purchases':[]}
  def save():
   with open(path+'.tmp','w',encoding='utf-8') as f:json.dump(s,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
   os.replace(path+'.tmp',path)
  if s.get('pending'):return {'error':'미확정 매입: 지급 보류','pending':s['pending']}
  counts={k:0 for k in LIMITS}
  for p in s.get('purchases',[]):
   sku=p.get('sku'); units=(p.get('response') or {}).get('units',[])
   if sku in counts:counts[sku]+=len(units) or 1
  prices={k:[] for k in LIMITS};last=0; now=time.time()
  with open('data/ledger.jsonl',encoding='utf-8') as f:
   for line in f:
    r=json.loads(line);last=max(last,int(r['seq']))
    if r.get('kind',r.get('type'))!='settle' or float(r.get('ts',0))<now-86400:continue
    d=r.get('data') or {};sku=d.get('sku');amount=d.get('amount')
    if sku in prices and isinstance(amount,(int,float)) and amount>0:prices[sku].append(amount)
  out=[];spent=0
  with httpx.Client(base_url=kit.market,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20) as c:
   w=c.get('/api/restock');w.raise_for_status()
   if not w.json().get('open'):return {'open':False,'window':w.json()}
   cat=c.get('/api/catalog');cat.raise_for_status();catalog={x['sku']:x for x in cat.json()}
   chain=c.get('/api/chain');chain.raise_for_status();credit=int(chain.json()['credit_wei'])
   for sku,limit in LIMITS.items():
    remaining=limit-counts[sku]
    if remaining<=0 or sku not in catalog or not prices[sku]:continue
    median=statistics.median(prices[sku])
    for i in range(remaining):
     q=c.post('/api/supply',json={'sku':sku,'qty':1})
     if q.status_code!=402:
      out.append({'sku':sku,'status':q.status_code,'error':'견적 불가'});break
     v=q.json();total=v.get('total');pay=v.get('pay') or {}
     if not eligible(sku,1,total,median,spent,s['committed']) or not all(k in pay for k in ('to','wei','data')) or 'quote' not in v:
      out.append({'sku':sku,'skipped':True,'total':total,'median':median});break
     if int(pay['wei'])!=total*credit:
      out.append({'sku':sku,'error':'체인 금액 불일치'});break
     s['committed']+=total;s['pending']={'sku':sku,'total':total,'quote':v['quote'],'phase':'before_pay','ts':int(now)};save()
     tx=kit.pay(pay['to'],int(pay['wei']),pay['data'],role='shop')
     s['pending']['tx_hash']=tx;s['pending']['phase']='paid';save();spent+=total
     r=c.post('/api/supply',json={'quote':v['quote'],'tx_hash':tx})
     try:body=r.json()
     except Exception:body={'raw':r.text}
     if r.status_code!=200 or not isinstance(body.get('units'),list) or len(body['units'])!=1:
      return {'error':'매입 확정 불명: 추가 지급 보류','pending':s['pending'],'response':body,'results':out}
     s['purchases'].append({'sku':sku,'total':total,'tx_hash':tx,'response':body});s['pending']=None;save()
     out.append({'sku':sku,'total':total,'median':median,'tx_hash':tx,'units':body['units']})
  return {'open':True,'spent':spent,'committed':s['committed'],'ledger_seq':last,'results':out}
 finally:
  os.unlink('data/supply.lock')
