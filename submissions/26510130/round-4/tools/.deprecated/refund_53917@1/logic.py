import os,json,httpx
P='refund_53917.json'
TX='0xbc5875c11dfbc2a449eee1ae39e0b81c49e6bd614ba4a07841a1c93425595ccb'
TO='0x5410761267af8dfecbfd8f4e78824d1f54c2d286'
SHOP='0x6a94bb9ba5d88ebde97bd23aafc3cb460f9965f7'
def run(args,kit):
 if os.path.exists(P):
  return {'existing':json.load(open(P)),'sent_again':False}
 def rpc(method,params):
  r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=20);r.raise_for_status();x=r.json();
  if x.get('error'): raise Exception(str(x['error']))
  return x['result']
 t=rpc('eth_getTransactionByHash',[TX]); receipt=rpc('eth_getTransactionReceipt',[TX]); chain=httpx.get(kit.market+'/api/chain',timeout=20).json(); wei=5887*int(chain['credit_wei'])
 valid=bool(t and receipt and t['from'].lower()==TO and t['to'].lower()==SHOP and kit.address('shop').lower()==SHOP and int(t['value'],16)==wei and int(receipt['status'],16)==1 and int(receipt['blockNumber'],16)==24651678)
 result={'verified':valid,'incoming':t,'receipt':receipt,'wei':str(wei)}
 if not valid or not args.get('execute'): return result
 state={'status':'sending','incoming_tx':TX,'recipient':TO,'credits':5887}
 with open(P,'x') as f: json.dump(state,f);f.flush();os.fsync(f.fileno())
 tx=kit.pay(TO,wei,'0x',role='shop')
 state.update(status='sent',refund_tx=tx)
 with open(P,'w') as f: json.dump(state,f);f.flush();os.fsync(f.fileno())
 return {'verified':True,'refund':state}
