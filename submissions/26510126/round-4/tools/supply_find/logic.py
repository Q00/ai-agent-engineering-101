import httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/ledger',params={'after':args.get('after',51900),'limit':1000},timeout=20); r.raise_for_status(); x=r.json(); x=x if isinstance(x,list) else x.get('records',x.get('ledger',[])); return {'matches':[v for v in x if args.get('unit','') in str(v.get('data',{}))]}
