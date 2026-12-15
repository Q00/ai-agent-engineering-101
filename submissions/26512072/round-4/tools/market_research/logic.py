import httpx

def run(args,kit):
 out={}; skus=set(args.get('skus') or []); query=(args.get('query') or '').lower()
 with httpx.Client(timeout=15) as c:
  for p in ['/api/restock','/api/supply-prices','/api/catalog']:
   r=c.get(kit.market+p); r.raise_for_status(); x=r.json()
   if p=='/api/catalog' and (skus or query):
    def match(v): return isinstance(v,dict) and (not skus or v.get('sku') in skus) and (not query or query in str(v).lower())
    if isinstance(x,list): x=[v for v in x if match(v)]
    elif isinstance(x,dict):
     if isinstance(x.get('items'),list): x={**x,'items':[v for v in x['items'] if match(v)]}
     elif isinstance(x.get('catalog'),list): x={**x,'catalog':[v for v in x['catalog'] if match(v)]}
     else: x={k:v for k,v in x.items() if match(v) or (k in skus and not query)}
   out[p]=x
  if args.get('quote'):
   q=args['quote']; r=c.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'sku':q['sku'],'qty':q.get('qty',1)})
   try: body=r.json()
   except ValueError: body=r.text
   out['quote']={'status':r.status_code,'body':body}
 return out
