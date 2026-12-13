import base64,json
import httpx
S='https://market.ourolabs.ai/api/shops';HEAD={'alg':'EIP191','typ':'JWT'}
def dec(s):return base64.urlsafe_b64decode(s+'='*(-len(s)%4))
def recover(j):
 from eth_account import Account
 from eth_account.messages import encode_defunct
 h,b,s=j.split('.')
 if json.loads(dec(h))!=HEAD:return ''
 return Account.recover_message(encode_defunct(primitive=f'{h}.{b}'.encode('ascii')),signature=dec(s)).lower()
def norm(s):return s.rstrip('/').removesuffix('/.well-known/agent-card.json').rstrip('/')
def do(c,k):
 r=c.get(S);r.raise_for_status();rows=[s for s in r.json()['shops'] if norm(s['url'])==norm(k.shop_url)]
 if len(rows)!=1:return {'ok':False,'stage':'registration'}
 p={'item':'diagnostic-not-a-sku','unit':'diagnostic-not-a-unit','price':0,'task':'diagnostic-only','claim':'A','warranty_hours':72,'private':True}
 j=k.sign_jwt(p,'shop');a=recover(j);reg=rows[0]['pubkey'].lower();body=json.loads(dec(j.split('.')[1]));return {'ok':reg==a==k.address('shop').lower() and body==p,'registered':reg,'recovered':a,'bytes':len(j),'has_cert':'cert' in body,'settleable':False}
def run(args,k):
 try:
  with httpx.Client(timeout=6,trust_env=False) as c:return do(c,k)
 except Exception as e:return {'ok':False,'stage':type(e).__name__}