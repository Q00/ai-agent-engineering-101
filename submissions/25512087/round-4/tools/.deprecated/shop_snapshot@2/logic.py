import httpx
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=20) as c:
  out={}
  for p in ['/api/inventory','/api/ledger']:
   r=c.get(kit.market.rstrip('/')+p,headers=h); x=r.json()
   if p=='/api/ledger' and isinstance(x,list): x=x[-30:]
   out[p]=x
  return out