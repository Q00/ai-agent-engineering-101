import httpx,json
def run(args,kit):
 r=httpx.get(kit.market+'/api/ledger',timeout=20);r.raise_for_status(); d=r.json()
 if isinstance(d,dict): return {'keys':list(d),'sample':{k:(v[-15:] if isinstance(v,list) else v) for k,v in d.items()}}
 return {'count':len(d),'sample':d[-15:]}
