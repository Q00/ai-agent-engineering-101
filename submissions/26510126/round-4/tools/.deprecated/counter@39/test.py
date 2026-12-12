from types import SimpleNamespace
from unittest.mock import Mock,patch

def test(run,kit):
 u={'sku':'Gca5eec8c','name':'하이탑','grade':'B','list_price':46860,'unit':'u','cert':{}}
 response=Mock(); response.json.return_value={'units':[u]}
 k=SimpleNamespace(market='https://market.ourolabs.ai',name='shop',shop_url='https://example.invalid',token=lambda r:'token',sign_jwt=Mock(return_value='signed'))
 with patch('httpx.get',return_value=response):
  r=run({'text':'하이탑 270 있나요?'},k); assert r['data']['checkout_jwt']=='signed' and '사이즈' in r['reply']
  assert run({'text':'하이탑 말고 우유'},k)['defer']
  assert run({'text':'Gca5eec8c B 46,860원 구매'},k)['data']['checkout_jwt']=='signed'
  assert run({'text':'요거트 있나요?'},k)['defer']
  k.sign_jwt.side_effect=ValueError('held'); assert run({'text':'하이탑 있나요?'},k)['defer']