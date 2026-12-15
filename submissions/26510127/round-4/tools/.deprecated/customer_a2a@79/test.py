import httpx

def test(run, kit):
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://example.test'; testing=True
        def token(self,r): return 'x'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item'] and p['price']>=300 and p['unit'] and p['shop_url'] and p['private'] is True
            return 'jwt'
    old=httpx.get
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'커튼 블루','category':'홈/커튼','list_price':1000,'grade':'A','units':[{'id':'u1','cert':{'x':1},'grade':'A'}],'qty':1},{'sku':'S2','name':'과자','category':'식품/과자','list_price':500,'grade':'B','qty':2}]}
    httpx.get=lambda *a,**k:R()
    try:
        a=run({'text':'커튼 가격 알려줘'},K()); assert '커튼' in a['reply'] and '600' in a['reply']
        b=run({'text':'커튼 결제할게요'},K()); assert b['data']['checkout_jwt']=='jwt'
        c=run({'text':'없는 소파'},K()); assert '현재 보유 카테고리' in c['reply']
    finally: httpx.get=old