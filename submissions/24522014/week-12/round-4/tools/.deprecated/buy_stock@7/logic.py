import httpx, time, math

def num(x, name):
    if isinstance(x, bool) or not isinstance(x, (int,float,str)): raise ValueError(name)
    try: v=float(x)
    except Exception: raise ValueError(name)
    if not math.isfinite(v) or v < 0: raise ValueError(name)
    return v

def run(args, kit):
    sku=args['sku']; qty=int(args.get('qty',1))
    if qty<1 or qty>20: raise ValueError('qty must be 1..20')
    mu=float(args.get('max_unit_cost',30000)); mt=float(args.get('max_total',100000)); mh=float(args.get('min_hours',24))
    if mu>30000 or mt>100000 or mh<24: raise ValueError('limits cannot be loosened')
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=30)
    if r.status_code!=402: return {'status':r.status_code,'body':r.json()}
    q=r.json(); quote=q.get('quote'); units=q.get('units'); total=q.get('total')
    if not isinstance(quote,str) or not quote: return {'blocked':'invalid quote'}
    if not isinstance(units,list) or len(units)!=qty: return {'blocked':'units missing or invalid'}
    try: totalv=num(total,'total')
    except ValueError: return {'blocked':'total invalid'}
    if totalv>mt: return {'blocked':'total exceeds limit'}
    now=time.time()
    for u in units:
        if not isinstance(u,dict) or u.get('kind')!='food': return {'blocked':'non-food unit'}
        try: cost=num(u['cost'],'cost'); exp=num(u['expires_at'],'expires_at')
        except (KeyError,ValueError): return {'blocked':'unit fields invalid'}
        if cost>mu or exp-now<mh*3600: return {'blocked':'unit limit or expiry invalid'}
    p=q.get('pay')
    if not isinstance(p,dict) or not isinstance(p.get('to'),str): return {'blocked':'missing payment recipient'}
    c=httpx.get(kit.market+'/api/chain',timeout=20)
    if c.status_code!=200: return {'blocked':'chain unavailable'}
    cj=c.json(); ma=cj.get('market_address'); cw=cj.get('credit_wei')
    if not isinstance(ma,str) or p['to'].lower()!=ma.lower(): return {'blocked':'payment recipient is not market wallet'}
    try:
        wei=int(p['wei']); credit=int(cw)
    except Exception: return {'blocked':'payment amount invalid'}
    if wei != int(totalv)*credit: return {'blocked':'payment amount mismatch'}
    tx=kit.pay(p['to'],wei,p.get('data','0x'),role='shop')
    body={'quote':quote,'tx_hash':tx}
    for _ in range(2):
        rr=httpx.post(kit.market+'/api/supply',headers=h,json=body,timeout=120)
        if rr.status_code!=503: return rr.json()
    return rr.json()
