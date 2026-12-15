import httpx,time
from collections import Counter
def inventory(body):
 units=body.get('units') if isinstance(body,dict) else None
 if not isinstance(units,list): return {'error':'unrecognized_inventory_format','total':None,'skus':None}
 groups={}
 for u in units:
  if not isinstance(u,dict): return {'error':'unrecognized_unit_format','total':None,'skus':None}
  sku=u.get('sku'); key=str(sku) if sku is not None else None
  if key not in groups: groups[key]={'sku':sku,'quantity':0,'grades':{},'expiries':{}}
  x=groups[key]; x['quantity']+=1
  grade=u.get('grade'); expiry=u.get('expires_at',u.get('expiry',u.get('expires')))
  for field,val in [('grades',grade),('expiries',expiry)]:
   label=str(val) if val is not None else 'unknown'; x[field][label]=x[field].get(label,0)+1
 return {'total':len(units),'skus':list(groups.values())}
def ledger(body,kit):
 if not isinstance(body,dict): return {'error':'unrecognized_ledger_format','latest_cursor':None,'by_kind':None}
 rows=body.get('entries',body.get('events',body.get('items')))
 cursor=body.get('next_cursor',body.get('cursor'))
 if not isinstance(rows,list): return {'error':'unrecognized_ledger_format','latest_cursor':cursor,'by_kind':None}
 counts=Counter(); address=kit.address('shop').lower(); name=kit.name
 for row in rows:
  if not isinstance(row,dict): continue
  vals=[row.get(x) for x in ('shop','shop_id','seller','seller_id','shop_address','seller_address')]
  if any(isinstance(v,str) and (v==name or v.lower()==address) for v in vals): counts[str(row.get('kind',row.get('type','unknown')))]+=1
 return {'latest_cursor':cursor,'by_kind':dict(counts),'scope':'returned_page_only'}
def run(args,kit):
 paths=args.get('paths') or ['/api/chain']; q=args.get('query') or {}; out=[]; headers={'authorization':'Bearer '+kit.token('shop'),'accept':'application/json'}
 for p in paths[:8]:
  try:
   r=httpx.get(kit.market.rstrip('/')+str(p),headers=headers,params=q,timeout=10)
   try: body=r.json()
   except Exception: body=r.text[:2000]
   item={'path':str(p),'status':r.status_code,'body':body}
   if args.get('compact') and r.is_success:
    path=str(p).split('?')[0].rstrip('/')
    if path=='/api/inventory': item['body']=inventory(body); item['observed_at']=int(time.time())
    elif path=='/api/ledger': item['body']=ledger(body,kit); item['observed_at']=int(time.time())
   out.append(item)
  except Exception as e: out.append({'path':str(p),'error':type(e).__name__,'detail':str(e)[:300]})
 return {'ok':True,'results':out}
