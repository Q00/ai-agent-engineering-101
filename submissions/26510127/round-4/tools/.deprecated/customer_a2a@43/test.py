import httpx

def test(run, kit):
    kit.testing=True
    kit.token=lambda role:'tok'
    kit.name='chaewoonee'; kit.shop_url='https://shop.example'
    def assert_fields(p):
        assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
        assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']=='https://shop.example'
    kit.sign_jwt=lambda p,r: (assert_fields(p) or 'jwt')
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','product_name':'포근한 이불','category':'침구/이불','unit_id':'u1','grade':'A','list_price':1000,'cert':'C','in_stock':True}]}
    httpx.get=lambda *a,**k:R()
    out=run({'text':'이불 구매할게요'},kit)
    assert out['data']['checkout_jwt']=='jwt'
    out=run({'text':'소파 있어요?'},kit)
    assert '현재 보유 카테고리' in out['reply']