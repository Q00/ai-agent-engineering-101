import httpx

def run(args, kit):
    addr = kit.address('shop')
    r = httpx.post('https://rpc-testnet.maroo.io', json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[addr,'latest']}, timeout=15)
    r.raise_for_status()
    j = r.json()
    if 'error' in j: return {'ok':False,'error':j['error']}
    wei = int(j['result'],16)
    return {'ok':True,'address':addr,'wei':wei,'credits':wei//10**15,'credit_wei':10**15}
