import httpx

def run(args, kit):
    sku=args['sku']; qty=int(args.get('qty',1))
    if qty<1 or qty>20: raise ValueError('qty must be 1..20')
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=30)
    if r.status_code!=402: return {'status':r.status_code,'body':r.json()}
    q=r.json(); p=q.get('pay') or {}; to=p.get('to')
    if not isinstance(to,str) or not to: raise ValueError('missing payment recipient')
    c=httpx.get(kit.market+'/api/chain',timeout=20)
    if c.status_code!=200: raise ValueError('chain unavailable')
    market_address=c.json().get('market_address')
    if not isinstance(market_address,str) or to.lower()!=market_address.lower(): raise ValueError('payment recipient is not market wallet')
    tx=kit.pay(to,int(p['wei']),p.get('data','0x'),role='shop')
    body={'quote':q['quote'],'tx_hash':tx}
    for _ in range(2):
        rr=httpx.post(kit.market+'/api/supply',headers=h,json=body,timeout=120)
        if rr.status_code!=503: return rr.json()
    return rr.json()
