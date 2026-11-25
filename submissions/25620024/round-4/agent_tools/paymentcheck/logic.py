import re,httpx

def run(args,kit):
 h=args.get('tx_hash','')
 if not re.fullmatch(r'0x[0-9a-fA-F]{64}',h): return {'error':'invalid_hash'}
 def rpc(m):
  r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':m,'params':[h]},timeout=10); r.raise_for_status(); return r.json().get('result')
 tx=rpc('eth_getTransactionByHash'); receipt=rpc('eth_getTransactionReceipt')
 if not tx or not receipt: return {'error':'transaction_or_receipt_missing','tx':tx,'receipt':receipt}
 c=httpx.get(kit.market+'/api/chain',timeout=10); c.raise_for_status(); credit=int(c.json()['credit_wei']); value=int(tx.get('value','0x0'),16)
 return {'tx_hash':h,'from':tx.get('from'),'to':tx.get('to'),'shop':kit.address('shop'),'to_shop':str(tx.get('to','')).lower()==kit.address('shop').lower(),'success':int(receipt.get('status','0x0'),16)==1,'wei':str(value),'credits':value//credit if value%credit==0 else None,'input':tx.get('input')}
