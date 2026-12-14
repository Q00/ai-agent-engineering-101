import time, secrets, httpx
def run(args, kit):
 r=httpx.get(kit.market+'/api/restock',params={'_':secrets.token_hex(12)},headers={'Cache-Control':'no-cache'},timeout=10)
 return {'status':r.status_code,'body':r.json(),'local_now':time.time(),'date':r.headers.get('date')}
