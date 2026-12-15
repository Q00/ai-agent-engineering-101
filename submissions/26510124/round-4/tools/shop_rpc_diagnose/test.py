def test(run,kit):
 import httpx
 class R:
  status_code=200
  text='{"jsonrpc":"2.0","id":1,"error":{"code":-32000,"message":"unavailable"}}'
  def raise_for_status(self): pass
  def json(self): return {'rpc':'https://rpc-testnet.maroo.io'}
 oldget,oldpost=httpx.get,httpx.post
 try:
  httpx.get=lambda *a,**k:R()
  httpx.post=lambda *a,**k:R()
  x=run({},kit)
  assert x['http_status']==200 and 'unavailable' in x['response_text'] and 'error' not in x
 finally:httpx.get,httpx.post=oldget,oldpost