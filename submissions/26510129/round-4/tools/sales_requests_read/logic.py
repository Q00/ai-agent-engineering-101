import httpx,json,os

def run(args,kit):
 rows=[]; after=0
 with httpx.Client(timeout=20) as c:
  for _ in range(1000):
   r=c.get(kit.market+'/api/ledger',params={'after':after});r.raise_for_status();page=r.json()
   if not isinstance(page,list): raise ValueError('unexpected ledger shape')
   if not page: break
   rows.extend(page); new=page[-1]['seq']
   if new<=after: raise ValueError('ledger did not advance')
   after=new
   if len(page)<500: break
  else: raise ValueError('ledger pagination limit')
  costs={}
  for x in rows:
   d=x.get('data',{})
   if x.get('kind')=='supply' and str(d.get('shop','')).lower()==kit.name.lower():
    units=d.get('units',[]); qty=d.get('qty',len(units))
    if qty:
     cost=(d.get('total',0)+d.get('storage',0)+d.get('fees',0))/qty
     for u in units: costs[u]=cost
  sales=[]
  for x in rows:
   d=x.get('data',{})
   if x.get('kind')!='settle': continue
   shop=str(d.get('shop','')).rstrip('/')
   if shop.lower()!=kit.name.lower() and shop!=kit.shop_url.rstrip('/') and not shop.lower().endswith('/shop/'+kit.name.lower()): continue
   detail=dict(d)
   if d.get('sealed'):
    sr=c.get(kit.market+'/api/ledger/sealed',params={'seq':x['seq']},headers={'authorization':'Bearer '+kit.token('shop')})
    if sr.is_success:
     sd=sr.json(); detail['sealed_detail']=sd
     for key in ('data','details','payload'):
      if isinstance(sd.get(key),dict): detail.update(sd[key])
   unit=detail.get('unit'); cost=costs.get(unit);price=detail.get('amount');fee=detail.get('shop_fee')
   sales.append({'seq':x['seq'],'ts':x.get('ts'),'order':detail.get('order'),'unit':unit,'sku':detail.get('sku'),'name':detail.get('name'),'price':price,'unit_cost':cost,'shop_fee':fee,'cash_left':price-cost-fee if all(isinstance(v,(int,float)) for v in (price,cost,fee)) else None,'ledger_data':detail})
 try:
  with open('logs/sales.jsonl',encoding='utf-8') as f: seen={json.loads(line)['seq'] for line in f if line.strip()}
 except FileNotFoundError: seen=set()
 new=[x for x in sales if x['seq'] not in seen]
 if new and not kit.testing:
  os.makedirs('logs',exist_ok=True)
  with open('logs/sales.jsonl','a',encoding='utf-8') as f:
   for x in new: f.write(json.dumps(x,ensure_ascii=False)+'\n')
 try:
  with open('unmet_requests.jsonl',encoding='utf-8') as f: unmet=[json.loads(x) for x in f if x.strip()][-30:]
 except FileNotFoundError: unmet=[]
 return {'count':len(sales),'matches':sales[-30:],'new_logged':len(new) if not kit.testing else 0,'unmet_requests':unmet,'last_seq':after}
