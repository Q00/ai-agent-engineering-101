import base64,hashlib,json,re,time
import httpx
S='https://market.ourolabs.ai/api/shops';R='https://rpc-testnet.maroo.io';HEAD={'alg':'EIP191','typ':'JWT'}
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
def check(c,k,j,diag=False):
 r=c.get(S);r.raise_for_status();u=norm(k.shop_url)
 rows=[s for s in r.json()['shops'] if norm(s['url'])==u]
 if len(rows)!=1:return {'ok':False,'stage':'registration','matches':len(rows)}
 reg=rows[0]['pubkey'].lower();local=k.address('shop').lower();probe=j is None
 if probe:j=k.sign_jwt({'diagnostic_only':True,'iat':int(time.time())},'shop')
 if not isinstance(j,str) or len(j)>16000 or not re.fullmatch(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+',j):raise ValueError('format')
 h,b,s=j.split('.');m=f'{h}.{b}'.encode();s=dec(s);body=dec(b);data=json.loads(body);head=json.loads(dec(h))
 addr=rec(c,kh(c,pref(m)),s)
 out=dict(ok=addr==reg and head==HEAD,registered=reg,recovered=addr,kit_address_match=reg==local,bytes=len(j),probe=probe,has_cert='cert' in data)
 if diag and probe and not out['ok']:
  msg=k.canon(data); sig=base64.b64decode(k.sign(data,'shop'));out['ordinary_sign']=rec(c,kh(c,pref(msg)),sig)==reg
  def cj(x):return json.dumps(x,separators=(',',':')).encode()
  options={'json_quoted':cj(m.decode()),'hex_text':m.hex().encode(),'0xhex_text':b'0x'+m.hex().encode(),'base64':base64.b64encode(m),'payload_canon':msg,'payload_segment':b.encode(),'full_prefixed':pref(m),'sha256_bytes':hashlib.sha256(m).digest(),'sha256_hex':hashlib.sha256(m).hexdigest().encode()}
  out['matching_variant']=next((label for label,v in options.items() if rec(c,kh(c,pref(v)),s)==reg),None)
  if not out['matching_variant'] and rec(c,kh(c,m),s)==reg:out['matching_variant']='raw_keccak'
 return out
def run(args,kit):
 try:
  with httpx.Client(timeout=6,trust_env=False,follow_redirects=False) as c:return check(c,kit,args.get('jwt'),args.get('diagnose') is True)
 except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError) as e:return {'ok':False,'stage':type(e).__name__}