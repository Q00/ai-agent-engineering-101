import httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); return {'units':[u for u in r.json()['units'] if u.get('sku') in args.get('skus',[])]}
