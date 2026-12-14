import json,time,httpx
from pathlib import Path
def run(args,kit):
 out={'at':time.time()}
 try:
  r=httpx.get(kit.market+'/api/chain',timeout=12);r.raise_for_status(); c=r.json();out['chain']=c
  rpc=c.get('rpc')
  if rpc!='https://rpc-testnet.maroo.io': raise ValueError('unexpected rpc host')
  r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_gasPrice','params':[]},timeout=12)
  out['http_status']=r.status_code;out['response_text']=r.text[:4000]
 except Exception as e:out['error']=str(e)
 p=Path('state/shop/rpc_diagnostic.json');p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(out,ensure_ascii=False))
 return out