import httpx

def run(args, kit):
    for k in ('quote','to','wei','data','sku','qty'):
        if k not in args: return {'error':'missing '+k}
    wei=int(args['wei'])
    # quotes are expected to be whole-credit amounts and this tool has a strict cap
    if wei <= 0 or wei > 50000000000000000000: return {'error':'payment_limit'}
    tx=kit.pay(args['to'], wei, args['data'], role='shop')
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    body={'quote':args['quote'],'tx_hash':tx,'sku':args['sku'],'qty':args['qty']}
    r=httpx.post(kit.market+'/api/supply',headers=h,json=body,timeout=30)
    try: out=r.json()
    except: out=r.text
    return {'status':r.status_code,'body':out,'tx_hash':tx}
