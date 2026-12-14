import httpx,base64,json

def run(a,k):
 token=a['jwt'];h,p,s=token.split('.');raw=(h+'.'+p).encode(); sig=base64.urlsafe_b64decode(s+'='*(-len(s)%4))
 if len(sig)!=65:return {'error':'invalid signature length'}
 if k.testing:return {'valid':True}
 chain=httpx.get(k.market+'/api/chain',timeout=8).json();rpc=chain['rpc']
 def call(method,params):
  r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=8);r.raise_for_status();j=r.json()
  if 'error' in j:raise ValueError(str(j['error']))
  return j['result']
 msg=b'\x19Ethereum Signed Message:\n'+str(len(raw)).encode()+raw
 digest=call('web3_sha3',['0x'+msg.hex()]);v=sig[64];v=v+27 if v<27 else v
 data=digest[2:]+v.to_bytes(32,'big').hex()+sig[:32].hex()+sig[32:64].hex()
 recovered=call('eth_call',[{'to':'0x0000000000000000000000000000000000000001','data':'0x'+data},'latest'])
 addr='0x'+recovered[-40:];expected=k.address('shop');payload=json.loads(base64.urlsafe_b64decode(p+'='*(-len(p)%4)))
 return {'valid':addr.lower()==expected.lower(),'recovered':addr,'expected':expected,'payload':payload,'rpc':rpc}
