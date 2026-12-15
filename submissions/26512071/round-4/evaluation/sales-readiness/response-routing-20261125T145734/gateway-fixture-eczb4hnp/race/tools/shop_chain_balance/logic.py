import httpx

def run(args, kit):
    if args != {}: return {'error':'unexpected arguments'}
    url='https://rpc-testnet.maroo.io'
    a=kit.address('shop')
    with httpx.Client(timeout=15) as c:
        responses=[]
        for method, params in [('eth_chainId',[]),('eth_getBalance',[a,'latest'])]:
            r=c.post(url,json={'jsonrpc':'2.0','id':1,'method':method,'params':params})
            r.raise_for_status()
            data=r.json()
            if not isinstance(data.get('result'),str): return {'error':'rpc unavailable'}
            responses.append(int(data['result'],16))
    if responses[0]!=450815: return {'error':'wrong chain'}
    return {'chain_id':responses[0],'address':a,'balance_wei':str(responses[1])}
