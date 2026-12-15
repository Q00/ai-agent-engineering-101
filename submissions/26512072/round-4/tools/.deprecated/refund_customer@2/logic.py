import httpx, os

def run(args, kit):
    to=args.get('to'); tx_hash=args.get('tx_hash'); amount=int(args.get('amount',0))
    if not to or not tx_hash or amount<=0:
        return {'ok':False,'error':'수취 지갑 주소, 원 결제 tx_hash, 양의 환불액이 모두 필요합니다'}
    path='notes.md'
    old=open(path,encoding='utf-8').read() if os.path.exists(path) else ''
    marker='환불 원거래 tx_hash='+tx_hash
    if marker in old:
        lines=[x for x in old.splitlines() if marker in x]
        return {'ok':False,'already_refunded':True,'tx_hash':tx_hash,'record':lines[-1] if lines else marker}
    r=httpx.get(kit.market+'/api/chain',timeout=20); r.raise_for_status()
    wei=int(r.json()['credit_wei'])
    if kit.testing: out='0x'+'0'*64
    else: out=kit.pay(to,amount*wei,'0x',role='shop')
    with open(path,'a',encoding='utf-8') as f:
        f.write('\n환불 원거래 tx_hash='+tx_hash+' 금액='+str(amount)+' 환불 tx_hash='+out+' 사유='+str(args.get('reason',''))+'\n')
    return {'ok':True,'to':to,'amount':amount,'tx_hash':out,'original_tx_hash':tx_hash,'reason':args.get('reason','')}
