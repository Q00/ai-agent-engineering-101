import base64,json,httpx
from logic import check,S,HEAD,pref

def test(run,kit):
 addr='0x'+'42'*20
 e=lambda x:base64.urlsafe_b64encode(x).decode().rstrip('=')
 h=e(json.dumps(HEAD).encode());p=e(b'{"diagnostic_only":true}');s=e(b'\x01'*64+b'\x1b')
 class K:
  shop_url='https://example.org';address=lambda self,r:addr
  sign_jwt=lambda self,payload,r:'.'.join((h,p,s))
 def recv(req):
  if str(req.url)==S:return httpx.Response(200,json={'shops':[{'url':'https://example.org','pubkey':addr}]})
  x=json.loads(req.content)
  if x['method']=='web3_sha3':
   assert bytes.fromhex(x['params'][0][2:])==pref(f'{h}.{p}'.encode());v='0x'+'00'*32
  else:
   assert x['method']=='eth_call' and x['params'][0]['data'][66:130]==f'{27:064x}';v='0x'+'0'*24+addr[2:]
  return httpx.Response(200,json={'result':v})
 with httpx.Client(transport=httpx.MockTransport(recv)) as c:
  x=check(c,K(),None);assert x['ok'] and not x['has_cert']