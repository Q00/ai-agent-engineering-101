import httpx

def run(args,kit):
 try:
  with httpx.Client(timeout=12) as c:
   r=c.get(kit.market+'/api/chain');r.raise_for_status(); facts=r.json()
   if facts.get('rpc')!='https://rpc-testnet.maroo.io' or facts.get('chain_id')!=450815: raise ValueError('unexpected chain configuration')
   a=kit.address('shop')
   def rpc(method,params):
    x=c.post(facts['rpc'],json={'jsonrpc':'2.0','id':1,'method':method,'params':params});x.raise_for_status();j=x.json()
    if 'error' in j or not isinstance(j.get('result'),str): raise ValueError('RPC error')
    return int(j['result'],16)
   chain=rpc('eth_chainId',[])
   if chain!=facts['chain_id']: raise ValueError('RPC chain mismatch')
   return {'ok':True,'address':a,'chain_id':chain,'balance_wei':rpc('eth_getBalance',[a,'latest']),'confirmed_nonce':rpc('eth_getTransactionCount',[a,'latest']),'pending_nonce':rpc('eth_getTransactionCount',[a,'pending']),'warning':'Nonce and balance do not enumerate transactions or prove absence of uncertain payments.'}
 except Exception as e:return {'ok':False,'error':str(e)}
