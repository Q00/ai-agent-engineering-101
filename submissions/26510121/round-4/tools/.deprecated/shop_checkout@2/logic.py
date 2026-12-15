import time, httpx

def run(args, kit):
    sku = str(args.get('sku') or '')
    unit = str(args.get('unit') or '')
    task = str(args.get('task') or '')
    price = args.get('price')
    if not sku or not unit or not task or not isinstance(price, int) or price < 0:
        return {'error':'sku, unit, task, price(int>=0)가 필요합니다.'}
    if getattr(kit, 'testing', False):
        units = [{'unit':'u1','sku':'G3314c8d9','grade':'B','list_price':2707}]
    else:
        h={'Authorization':'Bearer '+kit.token('shop'),'Accept':'application/json'}
        with httpx.Client(base_url=kit.market, headers=h, timeout=15) as c:
            r=c.get('/api/inventory')
            r.raise_for_status()
            body=r.json()
            units=body.get('units',[]) if isinstance(body,dict) else []
    found=next((u for u in units if isinstance(u,dict) and u.get('unit')==unit and u.get('sku')==sku),None)
    if not found:
        return {'error':'지정한 SKU/unit이 최신 재고에 없습니다.'}
    grade=found.get('grade')
    if grade not in (None,'A','B','C'):
        return {'error':'최신 재고의 grade가 공식 값이 아닙니다.'}
    payload={'id':task,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':task,'currency':'credits','iat':int(time.time()),'unit':unit,'claim':grade}
    if 'warranty_hours' in args and args['warranty_hours'] is not None:
        payload['warranty_hours']=args['warranty_hours']
    if 'private' in args and args['private'] is not None:
        payload['private']=args['private']
    jwt=kit.sign_jwt(payload,'shop')
    receipt={'shop':kit.name,'item':sku,'price':price,'task':task}
    return {'checkout_jwt':jwt,'receipt':receipt,'sig_seller':kit.sign(receipt,'shop'),'payload':payload}
