import httpx

def run(args,kit):
 try:
  r=httpx.get(kit.market+'/api/ledger',timeout=20);r.raise_for_status(); rows=r.json()
  if not isinstance(rows,list) or not rows: return {'ok':False,'error':'empty or invalid ledger'}
  seq=[x.get('seq') for x in rows if isinstance(x,dict)]
  contiguous=len(seq)==len(rows) and seq==list(range(1,len(rows)+1))
  matches=[x for x in rows if isinstance(x,dict) and x.get('kind')=='supply' and isinstance(x.get('data'),dict) and x['data'].get('shop')==kit.name]
  return {'ok':True,'contiguous_from_one':contiguous,'rows':len(rows),'last_seq':seq[-1] if seq else None,'shop':kit.name,'supply':matches,'note':'Completeness and payment outcomes must be verified independently before spending.'}
 except Exception as e:return {'ok':False,'error':str(e)}
