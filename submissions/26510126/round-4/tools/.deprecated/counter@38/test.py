from types import SimpleNamespace
from unittest.mock import Mock,patch

def test(run,kit):
    u={'sku':'G94e86947','grade':'B','list_price':21900,'unit':'u-test','cert':{}}
    get=Mock(); get.json.return_value={'units':[u]}
    jwt='header.payload.original-signature_0123456789'
    k=SimpleNamespace(market='https://market.ourolabs.ai',name='shop',shop_url='https://example.invalid',token=lambda r:'token',sign_jwt=Mock(return_value=jwt))
    with patch('httpx.get',return_value=get):
        r=run({'text':'G94e86947 B 21,900원 구매'},k); assert r['data']['checkout_jwt']==jwt
        r=run({'data':{'checkout':True,'sku':'G94e86947','grade':'B','price':21900}},k); assert r['data']['checkout_jwt']==jwt
        assert run({'text':'다시 보내주세요'},k)['defer']
        assert run({'text':'G94e86947 B 21,901원 구매'},k)['defer']
        k.sign_jwt.side_effect=ValueError('refused'); assert run({'text':'G94e86947 B 21,900원 구매'},k)['defer']
