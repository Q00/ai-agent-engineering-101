import httpx,time,unicodedata
from urllib.parse import urlsplit
def norm(v): return ''.join(unicodedata.normalize('NFKC',v).casefold().split())
def match(r,ts): return any(t in norm(str(r.get(f) or '')) for f in ('name','category','sku') for t in ts)
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; out={}; sk=set(args.get('skus',[])); ts=[norm(x) for x in args.get('terms',[]) if isinstance(x,str) and x.strip()]; lim=int(args.get('limit',10))
 if not 1<=lim<=50: raise ValueError('limit must be between 1 and 50')
 for p in args.get('paths',[]):
  if not isinstance(p,str) or not p.startswith('/api/') or p.startswith('//') or '\\' in p: raise ValueError('Expected a market API path')
  r=None; err=None
  for i in range(3):
   try:
    r=httpx.get(kit.market+p,headers=h,timeout=25); err=None
    if r.status_code not in (500,502,503,504): break
   except httpx.RequestError as e: err=str(e); r=None
   if i<2 and not kit.testing: time.sleep(.25*2**i)
  if r is None:
   out[p]={'status':None,'data':None,'error':'transport_error','detail':err,'attempts':i+1}; continue
  try:d=r.json()
  except ValueError:d=r.text
  ep=urlsplit(p).path
  if r.status_code==200 and ep=='/api/inventory':
   if sk:d['units']=[u for u in d['units'] if u['sku'] in sk]
   if ts:d['units']=[u for u in d['units'] if match(u,ts)][:lim]
  if r.status_code==200 and ep=='/api/catalog' and ts:
   rows=d if isinstance(d,list) else next((d[k] for k in ('items','catalog','skus','products','goods') if isinstance(d.get(k),list)),None)
   if rows is None:raise ValueError('Unexpected catalog response structure')
   d=[x for x in rows if match(x,ts)][:lim]
  if r.status_code==200 and ep=='/api/ledger' and args.get('own_settlements'):
   su=kit.shop_url.rstrip('/'); ids={kit.name,su,su+'/.well-known/agent-card.json'}; f=[]
   for x in d:
    z=x.get('data',{})
    if x.get('kind')=='settle' and (z.get('shop') or '').rstrip('/') in ids:f.append({'seq':x['seq'],'ts':x['ts'],**{k:z[k] for k in ('sku','amount','grade','sealed') if k in z}})
   d={'scanned_through':d[-1]['seq'] if d else None,'settlements':f[-lim:]}
  out[p]={'status':r.status_code,'data':d}
  if r.status_code==404:out[p].update({'error':'not_found','path':ep,'attempts':i+1,'hint':'Check the entity card and resource identifier; a 404 may be a missing route or missing resource.'})
  elif r.status_code>=500:out[p].update({'error':'server_error','attempts':i+1})
 return out
