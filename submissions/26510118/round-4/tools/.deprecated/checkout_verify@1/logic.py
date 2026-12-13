import base64,json,re,time
import httpx
S='https://market.ourolabs.ai/api/shops'; R='https://rpc-testnet.maroo.io'
def dec(s):return base64.urlsafe_b64decode(s+'='*(-len(s)%4))
def norm(s):return s.rstrip('/').removesuffix('/.well-known/agent-card.json').rstrip('/')
def rpc(c,m,p):
 r=c.post(R,json={'jsonrpc':'2.0','id':1,'method':m,'params':p});r.raise_for_status();x=r.json()
 if 'result' not in x:raise ValueError(m)
 return x['result']
def recover(c,j):
 if len(j)>16000 or not re.fullmatch(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+',j):raise ValueError('format')
 h,b,s=j.split('.');sig=dec(s);msg=f'{h}.{b}'.encode('ascii')
 if len(sig)!=65 or sig[-1] not in (0,1,27,28):raise ValueError('signature format')
 pref=b'\x19Ethereum Signed Message:\n'+str(len(msg)).encode()+msg
 hs=rpc(c,'web3_sha3',['0x'+pref.hex()])
 if not re.fullmatch(r'0x[0-9a-fA-F]{64}',hs):raise ValueError('hash')
 v=sig[-1]+27 if sig[-1]<2 else sig[-1]
 res=rpc(c,'eth_call',[{'to':'0x'+'0'*39+'1','data':hs+f'{v:064x}'+sig[:64].hex()},'latest'])
 if not re.fullmatch(r'0x0{24}[0-9a-fA-F]{40}',res):raise ValueError('no recovered address')
 return '0x'+res[-40:].lower()
def check(c,k,j):
 r=c.get(S);r.raise_for_status();u=norm(k.shop_url)
 rows=[s for s in r.json()['shops'] if norm(s['url'])==u]
 if len(rows)!=1:return {'ok':False,'stage':'shop_registration','matches':len(rows)}
 reg=rows[0]['pubkey'].lower();local=k.address('shop').lower()
 if not re.fullmatch(r'0x[0-9a-f]{40}',reg):raise ValueError('registration address')
 probe=j is None
 if probe:j=k.sign_jwt({'diagnostic_only':True,'iat':int(time.time())},'shop')
 if not isinstance(j,str):raise ValueError('format')
 addr=recover(c,j);payload=json.loads(dec(j.split('.')[1]));head=json.loads(dec(j.split('.')[0]))
 return {'ok':addr==reg and head=={'alg':'EIP191','typ':'JWT'},'registered':reg,'recovered':addr,'kit_address_match':reg==local,'bytes':len(j),'probe':probe,'has_cert':'cert' in payload}
def run(args,kit):
 try:
  with httpx.Client(timeout=7,trust_env=False,follow_redirects=False) as c:return check(c,kit,args.get('jwt'))
 except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError) as e:return {'ok':False,'stage':str(e) if type(e) is ValueError and str(e) in ('web3_sha3','eth_call','format','signature format','hash','no recovered address','registration address') else type(e).__name__}