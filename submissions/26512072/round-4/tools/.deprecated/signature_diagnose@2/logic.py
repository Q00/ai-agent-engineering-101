import httpx,base64

def run(a,k):
 if k.testing:return {'ok':True}
 rpc=httpx.get(k.market+'/api/chain',timeout=5).json()['rpc']
 def call(m,p):
  r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':m,'params':p},timeout=6);r.raise_for_status();return r.json()['result']
 def recover(msg,sig):
  msg=b'\x19Ethereum Signed Message:\n'+str(len(msg)).encode()+msg
  digest=call('web3_sha3',['0x'+msg.hex()]);v=sig[64];v=v+27 if v<27 else v
  packed=digest[2:]+v.to_bytes(32,'big').hex()+sig[:32].hex()+sig[32:64].hex()
  return '0x'+call('eth_call',[{'to':'0x0000000000000000000000000000000000000001','data':'0x'+packed},'latest'])[-40:]
 obj={'test':'diagnosis'};s=base64.b64decode(k.sign(obj,'shop'));j=k.sign_jwt(obj,'shop');h,p,sj=j.split('.');sig=base64.urlsafe_b64decode(sj+'='*(-len(sj)%4))
 return {'expected':k.address('shop'),'sign':recover(k.canon(obj),s),'jwt':recover((h+'.'+p).encode(),sig),'jwt_canonical_string':recover(k.canon(h+'.'+p),sig),'jwt_v':sig[64],'keccak_empty':call('web3_sha3',['0x'])}
