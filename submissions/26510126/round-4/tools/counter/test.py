from types import SimpleNamespace
from unittest.mock import Mock,patch
def test(run,kit):
 u={'sku':'Gca5eec8c','grade':'B','list_price':46860,'unit':'u','cert':{}}
 r=Mock(); r.json.return_value={'units':[u]}; k=SimpleNamespace(market='https://market.ourolabs.ai',name='shop',shop_url='https://example.invalid',token=lambda r:'x',sign_jwt=lambda p,r:'jwt')
 with patch('httpx.get',return_value=r):
  assert run({'text':'하이탑 있나요?'},k)['defer']
  assert run({'data':{'checkout':True,'sku':'Gca5eec8c','grade':'B','price':46860}},k)['data']['checkout_jwt']=='jwt'
  assert run({'text':'Gca5eec8c B 46,860원 구매'},k)['data']['checkout_jwt']=='jwt'
