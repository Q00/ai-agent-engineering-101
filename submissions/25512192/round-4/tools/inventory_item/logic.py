import httpx
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10);r.raise_for_status()
 return [u for u in r.json().get('data',r.json()).get('units',[]) if u.get('sku')==args['sku']]
