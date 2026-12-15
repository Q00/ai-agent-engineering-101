import httpx,os,json,time
from collections import defaultdict

def run(args,kit):
 base=kit.market.rstrip('/'); wallet=str(kit.address('shop')).lower(); headers={'authorization':'Bearer '+kit.token('shop')}; c=httpx.Client(timeout=25,headers=headers)
 entries=[]; seen=set(); after=0; pages=0; complete=True; urls={str(kit.shop_url).rstrip('/'),str(kit.name)}
 def walk(x):
  if isinstance(x,dict):
   yield x
   for v in x.values(): yield from walk(v)
  elif isinstance(x,list):
   for v in x: yield from walk(v)
 def ownwallet(x):
  keys=('shop_wallet','seller_wallet','wallet','seller_address','shop_address','owner_wallet','address')
  return any(isinstance(d.get(k),str) and d[k].lower()==wallet for d in walk(x) for k in keys)
 def batchof(b):
  if isinstance(b,list): return b
  if isinstance(b,dict):
   for k in ('entries','ledger','items','results'):
    if isinstance(b.get(k),list): return b[k]
  return []
 try:
  while pages<250:
   r=c.get(base+'/api/ledger',params={'after':after}); r.raise_for_status(); batch=batchof(r.json())
   fresh=[]
   for e in batch:
    if isinstance(e,dict) and e.get('seq') is not None and str(e['seq']) not in seen:
     seen.add(str(e['seq'])); entries.append(e); fresh.append(e)
   nums=[int(e['seq']) for e in fresh if str(e.get('seq','')).isdigit()]
   if not nums: break
   nxt=max(nums)
   if nxt<=after: break
   after=nxt; pages+=1
   if len(batch)<200: break
  else: complete=False
  # Historical shop URLs are learned from join records tied to this exact wallet.
  for e in entries:
   kind=str(e.get('kind',e.get('type',''))).lower()
   if 'join' not in kind or not ownwallet(e): continue
   for d in walk(e):
    for k in ('shop_url','seller_url','url','endpoint'):
     v=d.get(k)
     if isinstance(v,str) and v.startswith('http'): urls.add(v.rstrip('/'))
  def is_ours(e):
   if ownwallet(e): return True
   for d in walk(e):
    for k in ('shop_url','seller_url','shop','seller','merchant_url'):
     v=d.get(k)
     if isinstance(v,str) and (v.rstrip('/') in urls or v==kit.name): return True
   return False
  own=[e for e in entries if is_ours(e)]; costs={}; sales=[]; public_n=sealed_n=0
  for e in own:
   kind=str(e.get('kind',e.get('type',''))).lower(); d=e.get('data') if isinstance(e.get('data'),dict) else {}
   if 'supply' in kind:
    u=d.get('unit'); uid=(u.get('unit') or u.get('id')) if isinstance(u,dict) else u
    if uid is not None: costs[str(uid)]=d.get('cost',u.get('cost') if isinstance(u,dict) else None)
    if d.get('unit_id') is not None: costs[str(d['unit_id'])]=d.get('cost')
   if 'settle' not in kind and 'sale' not in kind: continue
   d=dict(d)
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
   if isinstance(d.get('shop_fee'),(int,float)): fee=d['shop_fee']
   elif isinstance(d.get('settlement_fee'),(int,float)): fee=d['settlement_fee']
   elif price is not None: fee=price//100+210
   else: fee=None
   if fee is None: fee_complete=False; fee_missing+=1
   else:
    fees+=fee
    if sku: bysku[str(sku)]['seller_settlement_fees_known']+=fee
   u=d.get('unit'); u=(u.get('unit') or u.get('id')) if isinstance(u,dict) else u; cost=costs.get(str(u)) if u is not None else None
   if cost is None and isinstance(d.get('cost'),(int,float)): cost=d['cost']
   if isinstance(cost,(int,float)):
    cost_total+=cost; cost_n+=1
    if sku: bysku[str(sku)]['purchase_cost_known']+=cost; bysku[str(sku)]['purchase_cost_units_known']+=1
  ir=c.get(base+'/api/inventory'); ir.raise_for_status(); ib=ir.json(); ib=ib.get('body',ib) if isinstance(ib,dict) else {}
  summary={'timestamp':int(time.time()),'shop':kit.name,'shop_wallet':kit.address('shop'),'current_shop_url':kit.shop_url,'historical_shop_urls':sorted(urls),'total_sales':len(sales),'public_sales':public_n,'sealed_sales':sealed_n,'ledger_entries_scanned':len(entries),'ledger_scan_complete':complete,'revenue_credits':revenue,'settlement_fees_credits_known_sum':fees if fee_complete else None,'settlement_fee_information_complete':fee_complete,'settlement_fee_units_missing':fee_missing,'purchase_cost_credits_known_sum':cost_total,'purchase_cost_units_known':cost_n,'purchase_cost_units_missing':max(0,len(sales)-cost_n),'realized_profit_estimate_credits':revenue-fees-cost_total if fee_complete and cost_n==len(sales) else None,'current_balance_credits':ib.get('balance') if isinstance(ib,dict) else None,'sales_by_sku':dict(bysku),'notes':['잔액은 현금 잔액이며 실현이익과 별도입니다.','판매자 수수료를 우선 사용하며 없으면 정산식(판매가 1% 내림+210)을 적용합니다.','불완전한 원가·수수료가 있으면 실현이익은 산출하지 않습니다.','과거 URL은 stable shop wallet과 연결된 ledger join 이벤트로 식별합니다.']}
  os.makedirs('logs',exist_ok=True)
  with open('logs/sales_summary.json','w',encoding='utf-8') as f: json.dump(summary,f,ensure_ascii=False,sort_keys=True)
  return summary
 finally: c.close()
