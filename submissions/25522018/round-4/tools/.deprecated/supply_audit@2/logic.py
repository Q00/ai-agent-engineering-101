import httpx

def run(args,kit):
 try:
  rows=[]; after=0; prev='0'*64
  for page in range(100):
   r=httpx.get(kit.market+'/api/ledger',params={'after':after},timeout=15);r.raise_for_status();batch=r.json()
   if not isinstance(batch,list):raise ValueError('invalid ledger page')
   if not batch:break
   for x in batch:
    if not isinstance(x,dict) or x.get('seq')!=after+1 or x.get('prev')!=prev or not isinstance(x.get('hash'),str):raise ValueError('ledger gap or broken links')
    after=x['seq'];prev=x['hash'];rows.append(x)
  else:raise ValueError('pagination limit reached')
  matches=[x for x in rows if x.get('round')==4 and x.get('kind')=='supply' and isinstance(x.get('data'),dict) and x['data'].get('shop')==kit.name]
  samples=[x for x in rows if x.get('round')==4 and x.get('kind')=='supply'][:2]
  return {'ok':True,'rows':len(rows),'last_seq':after,'shop':kit.name,'supply':matches,'supply_samples':samples,'note':'Successful ledger entries alone cannot exclude a paid but unconfirmed purchase.'}
 except Exception as e:return {'ok':False,'error':str(e)}
