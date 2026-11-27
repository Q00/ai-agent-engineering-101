import httpx
def run(args,kit):
 out={}
 with httpx.Client(timeout=8) as c:
  for p in ['/api/village','/api/forum?role=buyer','/api/shops']:
   r=c.get(kit.market+p);r.raise_for_status();out[p]=r.json()
 return out
