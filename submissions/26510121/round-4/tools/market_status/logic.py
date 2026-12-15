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
  for field,val in [('grades',u.get('grade')),('expiries',u.get('expires_at',u.get('expiry',u.get('expires'))))]:
   label=str(val) if val is not None else 'unknown'; x[field][label]=x[field].get(label,0)+1
 return {'total':len(units),'skus':list(groups.values())}
def ledger(body,kit):
 if not isinstance(body,list): return {'error':'unrecognized_ledger_format','latest_cursor':None,'by_kind':None,'scope':'returned_page_only'}
 counts=Counter(); seqs=[]; rounds=0; targets={str(kit.name).rstrip('/'),str(kit.shop_url).rstrip('/')}
 for row in body:
  if not isinstance(row,dict): continue
  if isinstance(row.get('seq'),int) and not isinstance(row.get('seq'),bool): seqs.append(row['seq'])
  if row.get('round')==4: rounds+=1
  data=row.get('data'); shop=data.get('shop') if isinstance(data,dict) else None
  if isinstance(shop,str) and shop.rstrip('/') in targets: counts[str(row.get('kind','unknown'))]+=1
 return {'latest_cursor':max(seqs) if seqs else None,'last_seq':next((r['seq'] for r in reversed(body) if isinstance(r,dict) and isinstance(r.get('seq'),int) and not isinstance(r.get('seq'),bool)),None),'max_seq':max(seqs) if seqs else None,'round4_count':rounds,'by_kind':dict(counts),'scope':'returned_page_only','page_count':len(body)}
def run(args,kit):
 paths=args.get('paths') or ['/api/chain']; q=args.get('query') or {}; out=[]; headers={'authorization':'Bearer '+kit.token('shop'),'accept':'application/json'}
 for p in paths[:8]:
  p=str(p); path=p if p.startswith('/') else '/'+p
  try:
   r=httpx.get(kit.market.rstrip('/')+path,headers=headers,params=q,timeout=10)
   try: body=r.json()
   except Exception: body=r.text[:2000]
   item={'path':path,'status':r.status_code,'body':body}
   if args.get('compact') and r.is_success:
    base=path.split('?')[0].rstrip('/')
    if base=='/api/inventory': item['body']=inventory(body); item['observed_at']=int(time.time())
    elif base=='/api/ledger': item['body']=ledger(body,kit); item['observed_at']=int(time.time())
   out.append(item)
  except Exception as e: out.append({'path':path,'error':type(e).__name__,'detail':str(e)[:300]})
 return {'ok':True,'results':out}
