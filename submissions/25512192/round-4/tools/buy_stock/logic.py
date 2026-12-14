import httpx

def run(args, kit):
    tx = kit.pay(args['to'], int(args['wei']), args.get('data','0x'), role='shop')
    r = httpx.post(kit.market+'/api/supply', headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}, json={'quote':args['quote'],'tx_hash':tx}, timeout=30)
    return r.json()
