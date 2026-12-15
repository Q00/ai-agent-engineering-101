import httpx

def run(args,kit):
 out={}; skus=set(args.get('skus',[]))
 with httpx.Client(timeout=15) as c:
  for p in ['/api/restock','/api/supply-prices','/api/catalog']:
   r=c.get(kit.market+p); r.raise_for_status(); x=r.json()
   if p=='/api/restock': out[p]=x
   elif isinstance(x,list): out[p]=[v for v in x if isinstance(v,dict) and v.get('sku') in skus]
   elif isinstance(x,dict): out[p]={k:v for k,v in x.items() if k in skus or (isinstance(v,dict) and v.get('sku') in skus)}
 return out
