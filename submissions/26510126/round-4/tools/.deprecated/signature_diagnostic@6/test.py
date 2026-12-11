from types import SimpleNamespace
from unittest.mock import Mock,patch
import base64,json
def test(run,kit):
 k=SimpleNamespace(canon=lambda x:b'{}',sign=lambda x,r:base64.b64encode(b'\x01'*64+b'\x1b').decode(),address=lambda r:'0x'+'12'*20,market='https://market.ourolabs.ai',token=lambda r:'token',name='shop',shop_url='https://example.com',sign_jwt=lambda p,r:'e30.e30.'+base64.urlsafe_b64encode(b'\x01'*64+b'\x1b').decode().rstrip('='))
 def post(url,json,timeout):
  m=Mock();m.json.return_value={'result':('0x'+'ab'*32) if json['method']=='web3_sha3' else ('0x'+'00'*12+'7e5f4552091a69125d5dfcb7b8c2659029395bdf')};return m
 def get(*a,**kw):
  m=Mock();m.json.return_value={'units':[{'sku':'G54e1148a','grade':'C','unit':'u','cert':{},'list_price':5310}]};return m
 with patch('httpx.post',side_effect=post),patch('httpx.get',side_effect=get):
  result=run({},k);assert result['control_pass'] and not result['sign_matches'] and not result['jwt_matches']
