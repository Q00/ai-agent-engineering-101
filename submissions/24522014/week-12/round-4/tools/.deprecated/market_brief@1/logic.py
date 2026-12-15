import httpx

def run(args, kit):
    base=kit.market
    h={'authorization':'Bearer '+kit.token('shop')}
    inv=httpx.get(base+'/api/inventory',headers=h,timeout=10).json()
    rest=httpx.get(base+'/api/restock',timeout=10).json()
    result={'inventory':inv,'restock':rest}
    for path,key in [('/api/balance','balance'),('/api/wallet','wallet')]:
        try:
            r=httpx.get(base+path,headers=h,timeout=10)
            if r.status_code<300:
                result[key]=r.json()
                break
        except Exception:
            pass
    if isinstance(inv,dict):
        for k in ('balance','credits','wallet_balance'):
            if k in inv:
                result['balance']=inv[k]
                break
    return result
