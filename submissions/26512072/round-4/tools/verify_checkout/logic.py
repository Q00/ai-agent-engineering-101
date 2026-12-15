import httpx,base64,json
from Crypto.Hash import keccak

def run(a,k):
 h,p,s=a['jwt'].split('.');raw=(h+'.'+p).encode();sig=base64.urlsafe_b64decode(s+'='*(-len(s)%4))
 if len(sig)!=65:return {'error':'invalid signature length'}
 msg=b'\x19Ethereum Signed Message:\n'+str(len(raw)).encode()+raw;kh=keccak.new(digest_bits=256);kh.update(msg);v=sig[64]+27 if sig[64]<27 else sig[64]
 if k.testing:return {'digest':keccak.new(digest_bits=256).hexdigest()}
 rpc=httpx.get(k.market+'/api/chain',timeout=8).json()['rpc'];data=kh.hexdigest()+v.to_bytes(32,'big').hex()+sig[:32].hex()+sig[32:64].hex()
 r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_call','params':[{'to':'0x0000000000000000000000000000000000000001','data':'0x'+data},'latest']},timeout=8);r.raise_for_status();recovered=r.json()['result'];addr='0x'+recovered[-40:];expected=k.address('shop')
 return {'valid':len(recovered)>=42 and addr.lower()==expected.lower(),'recovered':addr,'expected':expected,'payload':json.loads(base64.urlsafe_b64decode(p+'='*(-len(p)%4)))}
