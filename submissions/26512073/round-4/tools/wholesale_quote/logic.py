import httpx

def run(args, kit):
    sku, qty = args.get('sku'), args.get('qty',1)
    if not isinstance(sku,str) or not sku.strip() or type(qty) is not int or not 1 <= qty <= 20:
        return {'error':'invalid sku or qty'}
    r = httpx.post('https://market.ourolabs.ai/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'sku':sku,'qty':qty},timeout=8)
    return {'status':r.status_code,'data':r.json()}
