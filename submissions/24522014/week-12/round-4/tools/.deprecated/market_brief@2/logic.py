import httpx
import time

def _num(v):
    try:
        return float(v)
    except Exception:
        return None

def run(args, kit):
    base=kit.market
    h={'authorization':'Bearer '+kit.token('shop')}
    inv=httpx.get(base+'/api/inventory',headers=h,timeout=10).json()
    rest=httpx.get(base+'/api/restock',timeout=10).json()
    src=rest if isinstance(rest,dict) else {}
    if isinstance(inv,dict) and isinstance(inv.get('restock'),dict) and 'opens_at' in inv['restock']:
        src=inv['restock']
    o=_num(src.get('opens_at'))
    c=_num(src.get('closes_at'))
    now=time.time()
    if o is None or c is None:
        restock={'open_now':False,'seconds_left':0,'sleep_seconds':300}
    else:
        open_now=o<=now<=c
        restock={'open_now':open_now,'seconds_left':int(c-now) if open_now else 0,'sleep_seconds':0 if open_now else max(30,min(300,int(o+3-now)))}
    stock={}
    units=inv.get('units') if isinstance(inv,dict) else inv
    if isinstance(units,list):
        for u in units:
            if isinstance(u,dict):
                s=u.get('sku') or u.get('name') or '?'
                stock[s]=stock.get(s,0)+1
    result={'restock':restock,'stock':stock,'inventory':inv,'restock_raw':rest}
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
