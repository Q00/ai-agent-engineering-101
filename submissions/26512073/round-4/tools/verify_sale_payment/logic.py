import hashlib,re,httpx

def run(args, kit):
 h=args['tx_hash']; p=args['price']; j=args['checkout_jwt']
 if not isinstance(h,str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}',h) or type(p) is not int or p-p//100<=210: return {'verified':False,'reason':'invalid input'}
 digest='0x'+hashlib.sha256(j.encode('ascii')).hexdigest()
 def rpc(method):
  r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':[h]},timeout=5); r.raise_for_status(); return r.json()['result']
 t=rpc('eth_getTransactionByHash'); r=rpc('eth_getTransactionReceipt')
 if not t or not r: return {'verified':False,'reason':'not found or pending; not proof of nonpayment'}
 checks={'hash':t['hash'].lower()==h.lower()==r['transactionHash'].lower(),'success':r['status']=='0x1','recipient':(t.get('to') or '').lower()==kit.address('shop').lower(),'amount':int(t['value'],16)==(p-p//100-210)*10**15,'checkout_binding':t['input'].lower()==digest}
 return {'verified':all(checks.values()),'checks':checks,'settlement_verified':False}
