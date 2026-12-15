import httpx,collections,time

def run(args,kit):
 with httpx.Client(timeout=20) as c:
  probes={}
  for q in ['?limit=1','?limit=500&offset=500','?limit=500&after=500','?limit=500&since=500','?limit=10000']:
   r=c.get(kit.market+'/api/ledger'+q); x=r.json(); probes[q]={'n':len(x) if isinstance(x,list) else None,'first':x[0].get('seq') if isinstance(x,list) and x else None,'last':x[-1].get('seq') if isinstance(x,list) and x else None}
  return probes
