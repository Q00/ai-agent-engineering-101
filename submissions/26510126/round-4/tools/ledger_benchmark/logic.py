import time,httpx
def run(args,kit):
 start=time.monotonic();after=0;n=0
 with httpx.Client(timeout=2) as c:
  for i in range(1000):
   r=c.get(kit.market+'/api/ledger',params={'after':after,'limit':500});r.raise_for_status(); p=r.json()
   if not p:break
   after=p[-1]['seq'];n+=1
 return {'seconds':round(time.monotonic()-start,2),'pages':n,'last':after}
