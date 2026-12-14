from types import SimpleNamespace
from unittest.mock import Mock,patch
def test(run,kit):
 units=[{'sku':'G12345678','grade':'B','list_price':46860,'unit':'u','cert':{}},{'sku':'G87654321','grade':'C','list_price':1200,'unit':'v','cert':{}}]
 r=Mock(); r.json.return_value={'units':units}; k=SimpleNamespace(market='https://market.ourolabs.ai',name='shop',shop_url='https://example.invalid',token=lambda r:'x',sign_jwt=lambda p,r:'jwt')
 with patch('httpx.get',return_value=r):
  assert run({'text':'물건 있나요?'},k)['defer']
  assert run({'data':{'checkout':True,'sku':'G12345678','grade':'B','price':46860}},k)['data']['checkout_jwt']=='jwt'
  assert run({'text':'G87654321 C 1,200원 구매'},k)['data']['checkout_jwt']=='jwt'
  assert run({'text':'G11111111 C 1,200원 구매'},k)['defer']
