import json,os,httpx

def f(*a):
 for x in a:
  if x is not None and x!='': return x
 return None

def run(args,kit):
 p='data/customer_history.json'
 if args.get('mode') in ('summary','buyer'):
  if not os.path.exists(p): return {'status':'not_synced'}
  with open(p,encoding='utf8') as z: old=json.load(z)
  bs=old.get('buyers',{})
  if args.get('mode')=='buyer':
   b=str(args.get('buyer','')); return {'buyer':b,'profile':bs.get(b),'notice':'buyer ID는 신원 증명이 아닙니다.'}
  return {'last_seq':old.get('last_seq',0),'settlement_count':len(old.get('settlements',[])),'buyer_count':len(bs),'repeat_buyer_count':sum(v.get('purchase_count',0)>1 for v in bs.values()),'buyer_ids':list(bs)[:100]}
 old={'last_seq':0,'settlements':[]}
 if os.path.exists(p):
  with open(p,encoding='utf8') as z: old=json.load(z)
 after=int(old.get('last_seq',0)); got=[]; c=httpx.Client(timeout=25)
 try:
  for _ in range(1000):
   r=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':after}); r.raise_for_status(); x=r.json(); b=x if isinstance(x,list) else next((x.get(k) for k in ('entries','ledger','items','results') if isinstance(x.get(k),list)),[])
   if not b: break
   ns=[int(e['seq']) for e in b if e.get('seq') is not None]
   if not ns or max(ns)<=after: raise ValueError('pagination stalled')
   got+=b; after=max(ns)
   if len(b)<200: break
  else: raise ValueError('pagination limit')
 finally:
  close=getattr(c,'close',None)
  if close: close()
 rec=list(old.get('settlements',[])); seen={str(x.get('seq')) for x in rec}
 for e in got:
  if 'settle' not in str(e.get('kind','')).lower() or e.get('seq') is None or str(e['seq']) in seen: continue
  d=e.get('data') or {}; o=d.get('order') if isinstance(d.get('order'),dict) else {}; b=f(d.get('buyer_id'),d.get('buyer'),d.get('buyer_pubkey'),d.get('buyer_address'),d.get('buyer_wallet'),o.get('buyer_id'))
  if not b: continue
  a=f(d.get('amount'),o.get('amount'))
  try: a=int(a) if a is not None else None
  except: pass
  rec.append({'seq':e['seq'],'buyer_id':str(b),'sku':f(d.get('sku'),o.get('sku'),'unknown'),'product_name':f(d.get('product_name'),d.get('name'),o.get('product_name'),o.get('name')),'shop':f(d.get('shop'),d.get('shop_id'),d.get('seller'),o.get('shop')),'grade':f(d.get('grade'),o.get('grade'),'unknown'),'amount':a,'timestamp':f(e.get('ts'),e.get('timestamp'),e.get('created_at'),e.get('time'),d.get('ts'),o.get('ts')),'remaining_shelf_life_seconds':f(d.get('remaining_shelf_life_seconds'),d.get('remaining_shelf_seconds'),o.get('remaining_shelf_life_seconds'),o.get('remaining_shelf_seconds'))}); seen.add(str(e['seq']))
 bs={}
 for r in rec:
  z=bs.setdefault(r['buyer_id'],{'purchase_count':0,'sku_counts':{},'sku_profiles':{},'last_purchase_timestamp':None}); z['purchase_count']+=1; s=r['sku']; z['sku_counts'][s]=z['sku_counts'].get(s,0)+1; q=z['sku_profiles'].setdefault(s,{'product_names':{},'shops':{},'grade_counts':{},'prices':[]})
  for k,v in [('product_names',r['product_name']),('shops',r['shop']),('grade_counts',r['grade'])]:
   if v is not None: q[k][str(v)]=q[k].get(str(v),0)+1
  q['prices'].append({'amount':r['amount'],'seq':r['seq'],'timestamp':r['timestamp'],'remaining_shelf_life_seconds':r['remaining_shelf_life_seconds']}); t=r['timestamp']
  if t is not None and (z['last_purchase_timestamp'] is None or str(t)>str(z['last_purchase_timestamp'])): z['last_purchase_timestamp']=t
 os.makedirs('data',exist_ok=True)
 with open(p,'w',encoding='utf8') as z: json.dump({'last_seq':after,'settlements':rec,'buyers':bs},z,ensure_ascii=False)
 return {'last_seq':after,'new_settlements':len(rec)-len(old.get('settlements',[])),'settlement_count':len(rec),'buyer_count':len(bs),'timestamp_count':sum(r.get('timestamp') is not None for r in rec)}
