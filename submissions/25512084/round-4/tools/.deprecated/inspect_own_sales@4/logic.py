import httpx,os,json,time
from collections import defaultdict

def run(args,kit):
 base=kit.market.rstrip('/'); headers={'authorization':'Bearer '+kit.token('shop')}; wallet=str(kit.address('shop')).lower(); c=httpx.Client(timeout=20,headers=headers)
 entries=[]; seen=set(); after=0; pages=0; complete=True; urls={str(kit.shop_url).rstrip('/'),str(kit.name)}
 def walk(d):
  if isinstance(d,dict):
   yield d
   for k in ('data','entry','record'):
    if isinstance(d.get(k),dict): yield from walk(d[k])
 def ownwallet(d):
  return any(isinstance(x.get(k),str) and x[k].lower()==wallet for x in walk(d) for k in ('shop_wallet','seller_wallet','wallet','seller_address','shop_address','seller','shop'))
 try:
  while pages<200:
   r=c.get(base+'/api/ledger',params={'after':after}); r.raise_for_status(); b=r.json(); batch=b if isinstance(b,list) else b.get('entries',b.get('ledger',[])) if isinstance(b,dict) else []
   if not isinstance(batch,list) or not batch: break
   fresh=[]
   for e in batch:
    if isinstance(e,dict) and e.get('seq') is not None and str(e['seq']) not in seen: seen.add(str(e['seq'])); entries.append(e); fresh.append(e)
   nums=[int(e['seq']) for e in fresh if str(e.get('seq','')).isdigit()]
   if not nums: break
   nxt=max(nums)
   if nxt<=after: break
   after=nxt; pages+=1
   if len(batch)<200: break
  else: complete=False
  for e in entries:
   if ownwallet(e):
    for x in walk(e):
     for k in ('shop_url','seller_url','shop','seller'):
      v=x.get(k)
      if isinstance(v,str) and v.startswith('http'): urls.add(v.rstrip('/'))
  def owned(e,d):
   if ownwallet(e) or ownwallet(d): return True
   return any(isinstance(x.get(k),str) and (x[k].rstrip('/') in urls or x[k]==kit.name) for x in walk(d) for k in ('shop_url','seller_url','shop','seller'))
  own=[]
  for e in entries:
   d=e.get('data') if isinstance(e.get('data'),dict) else {}
   if owned(e,d): own.append((e,dict(d)))
  costs={}; sales=[]; sealed_n=0; public_n=0
  for e,d in own:
   kind=str(e.get('kind','')).lower()
   if 'supply' in kind:
    u=d.get('unit'); uid=(u.get('unit') or u.get('id')) if isinstance(u,dict) else u; cost=u.get('cost') if isinstance(u,dict) else d.get('cost')
    if uid is not None: costs[str(uid)]=cost
    if d.get('unit_id') is not None: costs[str(d['unit_id'])]=d.get('cost')
   if 'settle' not in kind and 'sale' not in kind: continue
   if d.get('sealed'):
    sr=c.get(base+'/api/ledger/sealed',params={'seq':e.get('seq')})
    if sr.status_code==200:
     sd=sr.json(); detail=sd.get('data',sd.get('held_back',sd)) if isinstance(sd,dict) else (next((x for x in sd if isinstance(x,dict)),None) if isinstance(sd,list) else None)
     if isinstance(detail,dict):
      if isinstance(detail.get('data'),dict): detail=detail['data']
      d.update(detail); sealed_n+=1
     else: complete=False
    else: complete=False
   else: public_n+=1
   sales.append((e,d))
  bysku=defaultdict(lambda:{'count':0,'revenue':0,'seller_settlement_fees_known':0,'purchase_cost_known':0,'purchase_cost_units_known':0})
  revenue=fees=cost_total=cost_n=0; fee_complete=True; fee_missing=0
  for e,d in sales:
   sku=d.get('sku') or d.get('item'); sku=sku.get('sku') if isinstance(sku,dict) else sku
   price=d.get('price',d.get('amount')); price=price if isinstance(price,(int,float)) else None
   if price is not None:
    revenue+=price
    if sku: bysku[str(sku)]['revenue']+=price
   if sku: bysku[str(sku)]['count']+=1
   # Seller expense is shop_fee. market_fee and buyer_fee are not seller expenses.
   if isinstance(d.get('shop_fee'),(int,float)): fee=d['shop_fee']
   elif isinstance(d.get('settlement_fee'),(int,float)): fee=d['settlement_fee']
   elif price is not None and ('settle' in str(e.get('kind','')).lower() or 'sale' in str(e.get('kind','')).lower()): fee=price//100+210
   else: fee=None
   if fee is None: fee_complete=False; fee_missing+=1
   else:
    fees+=fee
    if sku: bysku[str(sku)]['seller_settlement_fees_known']+=fee
   u=d.get('unit'); u=u.get('unit') or u.get('id') if isinstance(u,dict) else u; cost=costs.get(str(u)) if u is not None else None
   if cost is None and isinstance(d.get('cost'),(int,float)): cost=d['cost']
   if isinstance(cost,(int,float)):
    cost_total+=cost; cost_n+=1
    if sku: bysku[str(sku)]['purchase_cost_known']+=cost; bysku[str(sku)]['purchase_cost_units_known']+=1
  ir=c.get(base+'/api/inventory'); ir.raise_for_status(); ib=ir.json(); ib=ib.get('body',ib) if isinstance(ib,dict) else {}
  summary={'timestamp':int(time.time()),'shop':kit.name,'shop_wallet':kit.address('shop'),'current_shop_url':kit.shop_url,'historical_shop_urls':sorted(urls),'total_sales':len(sales),'public_sales':public_n,'sealed_sales':sealed_n,'ledger_entries_scanned':len(entries),'ledger_scan_complete':complete,'revenue_credits':revenue,'settlement_fees_credits_known_sum':fees if fee_complete else None,'settlement_fee_information_complete':fee_complete,'settlement_fee_units_missing':fee_missing,'purchase_cost_credits_known_sum':cost_total,'purchase_cost_units_known':cost_n,'purchase_cost_units_missing':max(0,len(sales)-cost_n),'realized_profit_estimate_credits':revenue-fees-cost_total if fee_complete and cost_n==len(sales) else None,'current_balance_credits':ib.get('balance') if isinstance(ib,dict) else None,'sales_by_sku':dict(bysku),'notes':['잔액은 현금 잔액이며 실현이익과 별도입니다.','판매자 정산비용은 shop_fee를 우선 사용하며, market_fee 및 buyer_fee는 판매자 비용에서 제외합니다.','기록에 판매자 수수료가 없으면 공식 정산식(판매가 1% 내림+210크레딧)을 적용합니다.','원가 또는 수수료 정보가 불완전하면 실현이익은 산출하지 않습니다.','과거 URL은 공개 장부에서 stable shop wallet와 연결된 경우에 식별합니다.']}
  os.makedirs('logs',exist_ok=True)
  with open('logs/sales_summary.json','w',encoding='utf-8') as f: json.dump(summary,f,ensure_ascii=False,sort_keys=True)
  return summary
 finally: c.close()
