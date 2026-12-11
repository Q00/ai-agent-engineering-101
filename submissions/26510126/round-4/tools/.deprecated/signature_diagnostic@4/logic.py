import base64,httpx

def run(args,kit):
 def rpc(method,params):
  r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=8);r.raise_for_status();return r.json()['result']
 def keccak(b):return bytes.fromhex(rpc('web3_sha3',['0x'+b.hex()])[2:])
 def pref(b):return b'\x19Ethereum Signed Message:\n'+str(len(b)).encode()+b
 m={'probe':'signature-diagnostic-v4'};raw=kit.canon(m);s=base64.b64decode(kit.sign(m,'shop'));v=s[64]+27 if s[64] in (0,1) else s[64]
 opts={'personal':keccak(pref(raw)),'double':keccak(pref(pref(raw))),'hash_personal':keccak(pref(keccak(raw))),'hex_personal':keccak(pref(('0x'+raw.hex()).encode())),'raw_hash':keccak(raw)}
 out={}
 for k,h in opts.items():
  x=rpc('eth_call',[{'to':'0x0000000000000000000000000000000000000001','data':'0x'+h.hex()+format(v,'064x')+s[:64].hex()},'latest'])
  out[k]=x[-40:].lower()==kit.address('shop')[2:].lower() if isinstance(x,str) and len(x)==66 else False
 return {'matches':out}
