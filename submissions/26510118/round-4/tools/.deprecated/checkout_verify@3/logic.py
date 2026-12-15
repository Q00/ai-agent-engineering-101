import base64,json,re,time
import httpx
S='https://market.ourolabs.ai/api/shops';R='https://rpc-testnet.maroo.io';HEAD={'alg':'EIP191','typ':'JWT'}
N=0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141; GX=0x79be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798
KNOWN='0x7e5f4552091a69125d5dfcb7b8c2659029395bdf'
def dec(s):return base64.urlsafe_b64decode(s+'='*(-len(s)%4))
def norm(s):return s.rstrip('/').removesuffix('/.well-known/agent-card.json').rstrip('/')
def rpc(c,m,p):
 r=c.post(R,json={'jsonrpc':'2.0','id':1,'method':m,'params':p});r.raise_for_status();x=r.json()
 if 'result' not in x:raise ValueError(m)
 return x['result']
def kh(c,b):return rpc(c,'web3_sha3',['0x'+b.hex()])
def pref(m):return b'\x19Ethereum Signed Message:\n'+str(len(m)).encode()+m
def rec(c,hs,s):
 if not re.fullmatch(r'0x[0-9a-fA-F]{64}',hs) or len(s)!=65 or s[-1] not in (0,1,27,28):raise ValueError('signature format')
 v=s[-1]+27 if s[-1]<2 else s[-1]
 x=rpc(c,'eth_call',[{'to':'0x'+'0'*39+'1','data':hs+f'{v:064x}'+s[:64].hex()},'latest'])
 if not re.fullmatch(r'0x0{24}[0-9a-fA-F]{40}',x):raise ValueError('no recovery')
 return '0x'+x[-40:].lower()
def vector(c):
 h=kh(c,b'');s=(int(h,16)+GX)%N
 return h=='0xc5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470' and rec(c,h,GX.to_bytes(32,'big')+s.to_bytes(32,'big')+b'\x1b')==KNOWN
def check(c,k,j):
 r=c.get(S);r.raise_for_status();u=norm(k.shop_url);rows=[s for s in r.json()['shops'] if norm(s['url'])==u]
 if len(rows)!=1:return {'ok':False,'stage':'registration','matches':len(rows)}
 reg=rows[0]['pubkey'].lower();local=k.address('shop').lower();probe=j is None
 if probe:j=k.sign_jwt({'diagnostic_only':True,'iat':int(time.time())},'shop')
 if not isinstance(j,str) or len(j)>16000 or not re.fullmatch(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+',j):raise ValueError('format')
 h,b,s=j.split('.');m=f'{h}.{b}'.encode();sig=dec(s);body=dec(b);data=json.loads(body);head=json.loads(dec(h))
 hashed=kh(c,pref(m));addr=rec(c,hashed,sig)
 out=dict(ok=addr==reg and head==HEAD,registered=reg,recovered=addr,kit_address_match=reg==local,bytes=len(j),probe=probe,has_cert='cert' in data)
 if probe:
  out['known_vector_pass']=vector(c);out['v']=sig[-1]
  out['flip_v_matches']=rec(c,hashed,sig[:-1]+bytes([{0:1,1:0,27:28,28:27}[sig[-1]]]))==reg
  ordinary=base64.b64decode(k.sign(data,'shop'));out['ordinary_sign_matches']=rec(c,kh(c,pref(k.canon(data))),ordinary)==reg
 return out
def run(args,kit):
 if args.get('jwt') is not None:return {'ok':False,'stage':'real_jwt_check_not_enabled'}
 try:
  with httpx.Client(timeout=5,trust_env=False,follow_redirects=False) as c:return check(c,kit,None)
 except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError) as e:return {'ok':False,'stage':type(e).__name__}