def test(run, kit):
    import json
    class Resp:
        def raise_for_status(self): pass
        def json(self):
            return {'inventory': [
                {'sku':'SKU1','name':'포근한 이불','category':'침구/이불','grade':'A','unit_id':'U1','cert':'C1','list_price':1000},
                {'sku':'SKU1','name':'포근한 이불','category':'침구/이불','grade':'B','unit_id':'U2','cert':'C2','list_price':1000},
                {'sku':'SKU2','name':'카라멜 과자','category':'간식/과자','grade':'A','unit_id':'U3','list_price':2000}
            ]}
    import logic
    old = logic.httpx.get
    logic.httpx.get = lambda *a, **k: Resp()
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://shop.example'; testing=True
        def token(self, role): return 't'
        def sign_jwt(self, p, role):
            assert set(p) == {'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='SKU1' and p['unit']=='U1' and p['price']>=300
            return 'jwt'
    try:
        a = run({'text':'이불 결제할게','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]}, K())
        assert a['state']=='completed' and 'checkout_jwt' in a['data']
        assert '이불' in a['reply'] and '전액 환불' in a['reply']
        b = run({'text':'없는 소파','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]}, K())
        assert b['state']=='completed' and '카테고리' in b['reply']
    finally:
        logic.httpx.get = old