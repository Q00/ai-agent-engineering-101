import httpx,time,uuid

def run(args,kit):
    sku=args['sku']; task=args['task']
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status()
    units=[u for u in r.json()['units'] if u['sku']==sku]
    if not units: return {'error':'재고 없음'}
    u=units[0]
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':u['list_price'],'task':task,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u['cert'],'claim':u['grade']}
    return {'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':sku,'price':u['list_price'],'grade':u['grade'],'unit':u['unit']}
