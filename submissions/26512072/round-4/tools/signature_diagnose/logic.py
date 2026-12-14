import httpx,base64

def run(a,k):
 from Crypto.Hash import keccak
 def hash(x):
  h=keccak.new(digest_bits=256);h.update(x);return h.digest()
 if k.testing:return {'empty':hash(b'').hex()}
 rpc=httpx.get(k.market+'/api/chain',timeout=5).json()['rpc']
 def recover(msg,sig):
  data=b'\x19Ethereum Signed Message:\n'+str(len(msg)).encode()+msg;v=sig[64];v=v+27 if v<27 else v
  packed=hash(data).hex()+v.to_bytes(32,'big').hex()+sig[:32].hex()+sig[32:64].hex()
  r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_call','params':[{'to':'0x0000000000000000000000000000000000000001','data':'0x'+packed},'latest']},timeout=6);r.raise_for_status();return '0x'+r.json()['result'][-40:]
 obj={'test':'diagnosis'};s=base64.b64decode(k.sign(obj,'shop'));j=k.sign_jwt(obj,'shop');h,p,sj=j.split('.');sig=base64.urlsafe_b64decode(sj+'='*(-len(sj)%4))
 return {'expected':k.address('shop'),'sign':recover(k.canon(obj),s),'jwt':recover((h+'.'+p).encode(),sig),'empty':hash(b'').hex()}
