import httpx
def run(args,kit):
 data=httpx.get(kit.market+'/api/catalog',timeout=25).json()
 terms=args.get('terms',[])
 return [x for x in data if any(t in x.get('name','') for t in terms)][:args.get('limit',30)]