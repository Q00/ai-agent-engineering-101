import json,base64,httpx
from logic import check,S,R

def test(run,kit):
 addr='0x'+'42'*20
 enc=lambda x:base64.urlsafe_b64encode(x).decode().rstrip('=')
 h=enc(b'{"alg":"EIP191","typ":"JWT"}'); p=enc(b'{"diagnostic_only":true}'); sig=enc(b'\x01'*64+b'\x1b'); jwt='.'.join((h,p,sig))
 class K:
  shop_url='https://example.org'; address=lambda s,r:addr
  def sign_jwt(self,p,r):
   assert p['diagnostic_only'] is True and r=='shop';return jwt
 got=[]
 def recv(req):
  if str(req.url)==S:return httpx.Response(200,json={'shops':[{'url':'https://example.org','pubkey':addr}]})
  assert str(req.url)==R;x=json.loads(req.content);got.append(x['method'])
  if x['method']=='web3_sha3':
   assert bytes.fromhex(x['params'][0][2:])==b'\x19Ethereum Signed Message:\n'+str(len(h)+len(p)+1).encode()+f'{h}.{p}'.encode();v='0x'+'00'*32
  else:
   assert x['method']=='eth_call' and x['params'][0]['data'][66:130]==f'{27:064x}';v='0x'+'0'*24+addr[2:]
  return httpx.Response(200,json={'result':v})
 with httpx.Client(transport=httpx.MockTransport(recv)) as c:
  a=check(c,K(),None);assert a['ok'] and not a['has_cert'] and a['bytes']==len(jwt)
  assert got==['web3_sha3','eth_call']
 assert not run if False else True