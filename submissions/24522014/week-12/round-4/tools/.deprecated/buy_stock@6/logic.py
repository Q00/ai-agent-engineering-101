import httpx
import time


def _num(x, name):
    if isinstance(x, bool) or not isinstance(x, (int, float, str)):
        raise ValueError(name + ' invalid')
    try:
        v=float(x)
    except Exception:
        raise ValueError(name + ' invalid')
    if v < 0:
        raise ValueError(name + ' invalid')
    return v


def run(args, kit):
    sku=args['sku']; qty=int(args.get('qty', 1))
    if qty < 1 or qty > 20: raise ValueError('qty must be 1..20')
    max_unit=float(args.get('max_unit_cost', 30000))
    max_total=float(args.get('max_total', 100000))
    min_hours=float(args.get('min_hours', 24))
    if max_unit > 30000 or max_total > 100000 or min_hours < 24:
        raise ValueError('limits cannot be loosened')
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.post(kit.market+'/api/supply', headers=h, json={'sku':sku,'qty':qty}, timeout=30)
    if r.status_code != 402: return {'status':r.status_code,'body':r.json()}
    q=r.json(); src=q.get('quote', q)
    if not isinstance(src, dict): return {'blocked':'invalid quote','quote':q}
    units=src.get('units', q.get('units'))
    total=src.get('total', q.get('total'))
    if not isinstance(units, list) or not units:
        return {'blocked':'units missing or invalid','quote':{'total':total}}
    try: totalv=_num(total,'total')
    except ValueError: return {'blocked':'total missing or invalid','quote':{'total':total}}
    if totalv > max_total: return {'blocked':'total exceeds limit','quote':{'total':total,'units':units}}
    now=time.time()
    for u in units:
        if not isinstance(u,dict) or 'kind' not in u or 'cost' not in u:
            return {'blocked':'unit fields missing or invalid','quote':{'total':total,'units':units}}
        if u.get('kind') != 'food': return {'blocked':'non-food unit','quote':{'total':total,'units':units}}
        try: cost=_num(u['cost'],'cost')
        except ValueError: return {'blocked':'cost missing or invalid','quote':{'total':total,'units':units}}
        if cost > max_unit: return {'blocked':'unit cost exceeds limit','quote':{'total':total,'units':units}}
        if 'expires_at' not in u:
            return {'blocked':'expiry missing or invalid','quote':{'total':total,'units':units}}
        try: remain=float(u['expires_at'])-now
        except Exception: return {'blocked':'expiry missing or invalid','quote':{'total':total,'units':units}}
        if remain < min_hours*3600:
            return {'blocked':'expiry too soon','quote':{'total':total,'units':units}}
    p=q.get('pay') or src.get('pay') or {}
    to=p.get('to')
    if not isinstance(to,str) or not to: return {'blocked':'missing payment recipient','quote':{'total':total,'units':units}}
    c=httpx.get(kit.market+'/api/chain', timeout=20)
    if c.status_code != 200: return {'blocked':'chain unavailable','quote':{'total':total,'units':units}}
    ma=c.json().get('market_address')
    if not isinstance(ma,str) or to.lower()!=ma.lower(): return {'blocked':'payment recipient is not market wallet','quote':{'total':total,'units':units}}
    tx=kit.pay(to,int(p['wei']),p.get('data','0x'),role='shop')
    body={'quote':q['quote'],'tx_hash':tx}
    for _ in range(2):
        rr=httpx.post(kit.market+'/api/supply',headers=h,json=body,timeout=120)
        if rr.status_code != 503: return rr.json()
    return rr.json()
