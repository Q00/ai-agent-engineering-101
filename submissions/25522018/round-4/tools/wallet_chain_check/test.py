def test(run,kit):
 import httpx
 old=httpx.Client
 class R:
  def __init__(self,j):self.j=j
  def raise_for_status(self):pass
  def json(self):return self.j
 class C:
  def __init__(self,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**kw):return R({'rpc':'https://rpc-testnet.maroo.io','chain_id':450815})
  def post(self,url,json):return R({'result':{'eth_chainId':hex(450815),'eth_getBalance':'0x10','eth_getTransactionCount':'0x0'}[json['method']]})
 try:
  httpx.Client=C
  x=run({},kit);assert x['ok'] and x['balance_wei']==16 and x['confirmed_nonce']==0
 finally:httpx.Client=old
