import base64,httpx
P=0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffefffffc2f
N=0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141
G=(0x79be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798,0x483ada7726a3c4655da4fbfc0e1108a8fd17b448a68554199c47d08ffb10d4b8)
def run(args,kit):
 def rpc(method,params):
  r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=8);r.raise_for_status();j=r.json()
  if 'error' in j: raise ValueError(str(j['error']))
  return j['result']
 def h(b):return bytes.fromhex(rpc('web3_sha3',['0x'+b.hex()])[2:])
 def pref(b):return b'\x19Ethereum Signed Message:\n'+str(len(b)).encode()+b
 def recover(d,v,r,s):
  return rpc('eth_call',[{'to':'0x0000000000000000000000000000000000000001','data':'0x'+d.hex()+format(v,'064x')+format(r,'064x')+format(s,'064x')},'latest'])
 # ECDSA with test private key 1 and nonce 1: R=G, r=G.x, s=z+r mod n.
 d=h(pref(b'positive control'));r=G[0]%N;s=(int.from_bytes(d,'big')+r)%N
 control=recover(d,27+(G[1]&1),r,s)
 m={'probe':'signature-diagnostic-v5'};raw=kit.canon(m);sig=base64.b64decode(kit.sign(m,'shop'));v=sig[64]+27 if sig[64] in (0,1) else sig[64]
 out={}
 for name,digest in {'personal':h(pref(raw)),'double':h(pref(pref(raw))),'hash_personal':h(pref(h(raw))),'hex_personal':h(pref(('0x'+raw.hex()).encode())),'raw_hash':h(raw)}.items():
  x=recover(digest,v,int.from_bytes(sig[:32],'big'),int.from_bytes(sig[32:64],'big'));out[name]=x[-40:].lower()==kit.address('shop')[2:].lower() if isinstance(x,str) and len(x)==66 else False
 return {'control_output':control,'control_pass':isinstance(control,str) and control[-40:].lower()=='7e5f4552091a69125d5dfcb7b8c2659029395bdf','matches':out,'signature_v':v}
