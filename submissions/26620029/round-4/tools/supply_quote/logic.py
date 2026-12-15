import httpx

def run(args,kit):
    sku=str(args.get('sku','')); qty=int(args.get('qty',1))
    if not sku or qty<1 or qty>20: return {'ok':False,'error':'sku and qty 1..20 required'}
    r=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'sku':sku,'qty':qty},timeout=20)
    try: data=r.json()
    except Exception: data={'text':r.text}
    return {'status':r.status_code,'data':data}
