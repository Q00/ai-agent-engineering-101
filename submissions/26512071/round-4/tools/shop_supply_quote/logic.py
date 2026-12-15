import httpx

def run(args, kit):
    sku=args.get('sku'); qty=args.get('qty')
    if not isinstance(sku,str) or not sku or not isinstance(qty,int) or qty<1 or qty>1:
        return {'ok':False,'error':'sku와 qty=1이 필요합니다'}
    r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty},headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    try: body=r.json()
    except Exception: body={'text':r.text}
    return {'status':r.status_code,'body':body}
