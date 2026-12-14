import time, secrets, httpx
def run(args, kit):
 last=None
 for i in range(2):
  try:
   r=httpx.get(kit.market+'/api/restock',params={'_':secrets.token_hex(12)},headers={'Cache-Control':'no-cache'},timeout=22)
   return {'status':r.status_code,'body':r.json(),'local_now':time.time(),'date':r.headers.get('date')}
  except httpx.HTTPError as e:
   last=str(e)
 return {'error':last,'local_now':time.time()}
