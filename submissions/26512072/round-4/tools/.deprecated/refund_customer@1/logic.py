import httpx

def run(args, kit):
    to=args.get('to')
    amount=int(args.get('amount',0))
    if not to or amount <= 0:
        return {'ok':False,'error':'수취 지갑 주소와 양의 환불액이 필요합니다'}
    r=httpx.get(kit.market+'/api/chain',timeout=20)
    r.raise_for_status()
    credit_wei=int(r.json()['credit_wei'])
    tx=kit.pay(to, amount*credit_wei, '0x', role='shop')
    return {'ok':True,'to':to,'amount':amount,'tx_hash':tx,'reason':args.get('reason','')}
