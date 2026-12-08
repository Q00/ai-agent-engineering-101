import httpx
def run(args,kit):
 out={}
 for q in ['', '?offset=500', '?after=500', '?since=500', '?limit=3', '?from=500', '?seq=500']:
  r=httpx.get(kit.market+'/api/ledger'+q,timeout=5);d=r.json(); out[q]={'status':r.status_code,'count':len(d) if isinstance(d,list) else None,'first':d[0].get('seq') if isinstance(d,list) and d else None,'last':d[-1].get('seq') if isinstance(d,list) and d else None}
 return out
