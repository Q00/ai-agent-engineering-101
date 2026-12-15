import os, json, time, httpx
from collections import defaultdict

def walk(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from walk(v)
 elif isinstance(x,list):
  for v in x: yield from walk(v)

def batchof(b):
 if isinstance(b,list): return b
 if isinstance(b,dict):
  for k in ('entries','ledger','items','results'):
   if isinstance(b.get(k),list): return b[k]
 return None

def number(x): return type(x) in (int,float)
def kind(e): return str(e.get('kind',e.get('type',''))).lower()
def unitid(u): return (u.get('unit') or u.get('id')) if isinstance(u,dict) else u

def collect(c,base,shop,wallet,url,max_pages=650):
 entries=[]; urls={str(url).rstrip('/'),str(shop)}; after=pages=0; reason='page_limit'; start=time.monotonic(); complete=False
 def ownwallet(e):
  return any(isinstance(d.get(k),str) and d[k].lower()==wallet.lower() for d in walk(e) for k in ('shop_wallet','seller_wallet','wallet','seller_address','shop_address','owner_wallet','address','pubkey'))
 while pages<max_pages:
  if time.monotonic()-start>140:
   reason='scan_time_limit'; break
  r=c.get(base+'/api/ledger',params={'after':after}); r.raise_for_status(); batch=batchof(r.json()); pages+=1
  if batch is None:
   reason='invalid_page'; break
  if not batch:
   complete=True; reason='end_of_ledger'; break
  fresh={int(e['seq']):e for e in batch if isinstance(e,dict) and str(e.get('seq','')).isdigit() and int(e['seq'])>after}
  if not fresh:
   reason='cursor_stalled'; break
  entries.extend(fresh.values()); after=max(fresh)
 for e in entries:
  if 'join' in kind(e) and ownwallet(e):
   for d in walk(e):
    for k in ('shop_url','seller_url','url','endpoint'):
     v=d.get(k)
     if isinstance(v,str) and v.startswith('http'): urls.add(v.rstrip('/'))
 def ours(e):
  return ownwallet(e) or any(isinstance(d.get(k),str) and d[k].rstrip('/') in urls for d in walk(e) for k in ('shop_url','seller_url','shop','seller','merchant_url','url'))
 costs={}; sales=[]; public_n=sealed_n=sealed_missing=0
 for e in entries:
  k=kind(e)
  if not any(t in k for t in ('settle','sale','supply')) or not ours(e): continue
  d=e.get('data') if isinstance(e.get('data'),dict) else {}
  if 'supply' in k:
   u=d.get('unit'); uid=unitid(u)
   if uid is not None: costs[str(uid)]=d.get('cost',u.get('cost') if isinstance(u,dict) else None)
   if d.get('unit_id') is not None: costs[str(d['unit_id'])]=d.get('cost')
  if 'settle' not in k and 'sale' not in k: continue
  d=dict(d)
  if d.get('sealed'):
   sr=c.get(base+'/api/ledger/sealed',params={'seq':e.get('seq')}); detail=None
   if sr.status_code==200:
    sd=sr.json(); detail=sd.get('data',sd.get('held_back',sd)) if isinstance(sd,dict) else (next((x for x in sd if isinstance(x,dict)),None) if isinstance(sd,list) else None)
   if isinstance(detail,dict):
    d.update(detail['data'] if isinstance(detail.get('data'),dict) else detail); sealed_n+=1
   else: sealed_missing+=1
  else: public_n+=1
  sales.append((e,d))
 bysku=defaultdict(lambda:{'count':0,'revenue':0,'seller_settlement_fees_known':0,'purchase_cost_known':0,'purchase_cost_units_known':0})
 revenue=fees=cost_total=cost_n=fee_missing=0; latest=None
 for e,d in sales:
  sku=d.get('sku') or d.get('item'); sku=sku.get('sku') if isinstance(sku,dict) else sku; s=bysku[str(sku)] if sku else None
  price=d.get('price',d.get('amount')); fee=d.get('shop_fee'); fee=fee if number(fee) else d.get('settlement_fee')
  if not number(fee): fee=price//100+210 if number(price) else None
  uid=unitid(d.get('unit')); cost=costs.get(str(uid)); cost=cost if number(cost) else d.get('cost')
  if s is not None: s['count']+=1
  if number(price):
   revenue+=price
   if s is not None: s['revenue']+=price
  if number(fee):
   fees+=fee
   if s is not None: s['seller_settlement_fees_known']+=fee
  else: fee_missing+=1
  if number(cost):
   cost_total+=cost; cost_n+=1
   if s is not None: s['purchase_cost_known']+=cost; s['purchase_cost_units_known']+=1
  if latest is None or int(e['seq'])>latest['seq']: latest={'seq':int(e['seq']),'ts':e.get('ts'),'sku':sku,'grade':d.get('grade'),'amount':price,'shop_fee':d.get('shop_fee'),'unit':uid}
 return {'historical_shop_urls':sorted(urls),'total_sales':len(sales),'public_sales':public_n,'sealed_sales':sealed_n,'sealed_sales_unresolved':sealed_missing,'ledger_entries_scanned':len(entries),'ledger_scan_complete':complete and not sealed_missing,'ledger_public_end_verified':complete,'ledger_scan_stop':reason,'ledger_last_seq':after,'ledger_pages':pages,'latest_sale':latest,'revenue_credits':revenue,'settlement_fees_credits_known_sum':fees if not fee_missing else None,'settlement_fee_information_complete':not fee_missing,'settlement_fee_units_missing':fee_missing,'purchase_cost_credits_known_sum':cost_total,'purchase_cost_units_known':cost_n,'purchase_cost_units_missing':len(sales)-cost_n,'realized_profit_estimate_credits':revenue-fees-cost_total if complete and not sealed_missing and not fee_missing and cost_n==len(sales) else None,'sales_by_sku':dict(bysku)}

def run(args,kit):
 base=kit.market.rstrip('/'); wallet=str(kit.address('shop')); headers={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=9,headers=headers) as c:
  summary=collect(c,base,kit.name,wallet,kit.shop_url)
  ir=c.get(base+'/api/inventory'); ir.raise_for_status(); ib=ir.json(); ib=ib.get('body',ib) if isinstance(ib,dict) else {}
 summary.update(timestamp=int(time.time()),shop=kit.name,shop_wallet=wallet,current_shop_url=kit.shop_url,current_balance_credits=ib.get('balance') if isinstance(ib,dict) else None,notes=['잔액은 현금 잔액이며 실현이익과 별도입니다.','판매자 수수료 우선, 누락 시 판매가 1% 내림+210 추정.','장부 또는 원가가 불완전하면 실현이익을 산출하지 않습니다.','과거 URL은 상점 지갑과 연결된 공개 join으로 확인합니다.'])
 if not kit.testing:
  os.makedirs('logs',exist_ok=True)
  with open('logs/sales_summary.json','w',encoding='utf-8') as f: json.dump(summary,f,ensure_ascii=False,sort_keys=True)
 return summary
