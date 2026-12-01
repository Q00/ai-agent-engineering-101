import httpx,time
def run(args,kit):
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=25);r.raise_for_status(); b=r.json(); skus=set(args.get('skus',[])); return {'observed_at':int(time.time()),'units':[{'sku':u.get('sku'),'name':u.get('name'),'grade':u.get('grade'),'expires_at':u.get('expires_at')} for u in b.get('units',[]) if u.get('sku') in skus]}
