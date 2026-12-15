import json
import types
import sys


def test(run, kit):
    class Resp:
        def json(self):
            return {'inventory': [{'sku':'S1','name':'고급 소파','category':'가구/소파','list_price':1000,'grade':'A','unit_id':'U1','cert':'C'}]}
    import httpx
    old = httpx.get
    httpx.get = lambda *a, **k: Resp()
    try:
        class K:
            market='https://market.ourolabs.ai'; name='x'; shop_url='https://x'; testing=True
            def token(self, r): return 't'
            def sign_jwt(self, p, r):
                assert set(p) == {'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
                assert p['item']=='S1' and p['unit']=='U1' and p['price']==600 and p['private'] is True
                return 'jwt'
        out = run({'text':'소파 구매할게요'}, K())
        assert out['data']['checkout_jwt']=='jwt'
        assert '전액 환불' in out['reply']
        out2 = run({'text':'책상'}, K())
        assert '현재 보유 카테고리' in out2['reply']
    finally:
        httpx.get = old
