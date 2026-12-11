from types import SimpleNamespace
from unittest.mock import Mock,patch
import base64

def test(run,kit):
    u={'sku':'G94e86947','grade':'B','list_price':21900,'unit':'u-test','cert':{}}
    get=Mock(); get.json.return_value={'units':[u]}
    sig=b'\x01'*64+b'\x1b'; jwt='e30.e30.'+base64.urlsafe_b64encode(sig).decode().rstrip('=')
    k=SimpleNamespace(market='https://market.ourolabs.ai',name='shop',shop_url='https://example.invalid',token=lambda r:'token',address=lambda r:'0x'+'12'*20,sign_jwt=Mock(return_value=jwt))
    h=Mock(); h.json.return_value={'result':'0x'+'ab'*32}
    recovered=Mock(); recovered.json.return_value={'result':'0x'+'00'*12+'12'*20}
    with patch('httpx.get',return_value=get),patch('httpx.post',side_effect=[h,recovered]):
        r=run({'text':'G94e86947 B 21,900원 구매'},k); assert r['data']['checkout_jwt']==jwt
    bad=Mock(); bad.json.return_value={'result':'0x'+'00'*32}
    with patch('httpx.get',return_value=get),patch('httpx.post',side_effect=[h,bad]): assert run({'data':{'checkout':True,'sku':'G94e86947','grade':'B','price':21900}},k)['defer']
    with patch('httpx.get',return_value=get): assert run({'text':'다시 보내주세요'},k)['defer']
