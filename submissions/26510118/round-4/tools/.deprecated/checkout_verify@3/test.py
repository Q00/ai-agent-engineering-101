import json,httpx
from logic import vector,R,GX,N

def test(run,kit):
 h='0xc5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'
 def recv(req):
  assert str(req.url)==R;x=json.loads(req.content)
  if x['method']=='web3_sha3':assert x['params']==['0x'];r=h
  else:
   assert x['params'][0]['data']==h+f'{27:064x}{GX:064x}{(int(h,16)+GX)%N:064x}';r='0x'+'0'*24+'7e5f4552091a69125d5dfcb7b8c2659029395bdf'
  return httpx.Response(200,json={'result':r})
 with httpx.Client(transport=httpx.MockTransport(recv)) as c: assert vector(c)
 assert run({'jwt':'test'},kit)['stage']=='real_jwt_check_not_enabled'