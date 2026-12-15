def test(run, kit):
    import json
    assert kit.testing
    calls=[]
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'겨울 소파','category':'가구/소파','grade':'A','unit_id':'u1','cert':'C1','list_price':1000},{'sku':'S1','name':'겨울 소파','category':'가구/소파','grade':'B','unit_id':'u2','cert':'C2','list_price':1000},{'sku':'S2','name':'고추장','category':'식품/장류','grade':'A','unit_id':'u3','list_price':2000}]}
    import logic
    old=logic.httpx.get
    logic.httpx.get=lambda *a,**k:(calls.append((a,k)) or R())
    kit.token=lambda role:'t'; kit.name='chaewoonee'; kit.shop_url='https://shop'; kit.sign_jwt=lambda p,r: (assert_fields(p) or 'jwt')
    def assert_fields(p):
        assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
        assert p['item']=='S1' and p['unit']=='u1' and p['price']==600 and p['shop_url']=='https://shop' and p['private'] is True
    a=run({'text':'소파 결제할게요'},kit)
    assert a['data']['checkout_jwt']=='jwt' and len(calls)==1
    calls.clear(); b=run({'text':'없는 커튼 있어요?'},kit)
    assert '현재 보유 카테고리' in b['reply'] and len(calls)==1
    logic.httpx.get=old