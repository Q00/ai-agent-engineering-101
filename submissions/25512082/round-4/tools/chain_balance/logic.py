import httpx
def run(args, kit):
 r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); r.raise_for_status(); j=r.json(); return {'address':kit.address('shop'),'rpc':j,'credits':int(j['result'],16)//10**15 if 'result' in j else None}
