import httpx
def run(args,kit):
 r=httpx.get(kit.market+'/api/agents',timeout=10);r.raise_for_status();name=str(args.get('name',''));return {'agents':[x for x in r.json().get('agents',[]) if name and name in x.get('name','')]}
