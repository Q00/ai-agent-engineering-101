import httpx,json,datetime
from decimal import Decimal

def run(args,kit):
    with httpx.Client(timeout=20) as c:
        base=kit.market.rstrip('/'); chain=c.get(base+'/api/chain'); chain.raise_for_status(); policy=chain.json(); addr=kit.address('shop')
        r=c.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[addr,'latest']}); r.raise_for_status(); data=r.json()
        if 'result' not in data: raise ValueError(str(data))
        wei=int(data['result'],16); cw=int(policy['credit_wei']); record={'role':'shop','address':addr,'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'wei':str(wei),'tOKRW':str(Decimal(wei)/Decimal(10**18)),'credits':str(Decimal(wei)/Decimal(cw)),'credit_wei':cw}
        if not kit.testing:
            with open('wallet_shop.json','w') as f: json.dump(record,f)
        out={'wallet':record,'policy':{k:policy[k] for k in ['credit_wei','market_fee_bps','network_fee_credits']}}
        for path in ['/api/inventory','/api/catalog','/api/demand','/api/restock','/api/supply-prices']:
            h={'authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else {}
            r=c.get(base+path,headers=h); out[path]={'status':r.status_code,'body':r.json()}
        return json.dumps(out,ensure_ascii=True)
