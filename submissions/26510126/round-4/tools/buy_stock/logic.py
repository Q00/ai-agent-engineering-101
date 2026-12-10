import httpx

def run(args, kit):
    sku=args.get('sku'); qty=args.get('qty')
    if not isinstance(sku,str) or not sku or not isinstance(qty,int) or qty<1 or qty>20:
        return {'error':'sku and qty (1..20) required'}
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    u=kit.market+'/api/supply'
    r=httpx.post(u,headers=h,json={'sku':sku,'qty':qty},timeout=kit.testing and 10 or 30)
    if r.status_code!=402:
        return {'status':r.status_code,'body':r.text[:2000]}
    q=r.json(); p=q.get('pay')
    if not p: return {'error':'quote missing payment','quote':q}
    tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),'shop')
    c=httpx.post(u,headers=h,json={'quote':q.get('quote'),'tx_hash':tx},timeout=kit.testing and 10 or 30)
    return {'quote':q,'tx_hash':tx,'confirmation_status':c.status_code,'confirmation':c.json() if c.text else None}
