import httpx,re
def run(a,k):
 tx=str(a.get('tx_hash',''))
 if not re.fullmatch(r'0x[0-9a-fA-F]{64}',tx): return {'error':'invalid hash'}
 def rpc(method):
  r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':[tx]},timeout=15);r.raise_for_status();return r.json()
 return {'transaction':rpc('eth_getTransactionByHash'),'receipt':rpc('eth_getTransactionReceipt')}
