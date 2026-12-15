def test(run, kit):
    import json
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'포근 소파','category':'가구/소파','list_price':1000,'units':[{'unit':'u1','grade':'A','cert':'c1'}]}]}
    import httpx
    old=httpx.get
    httpx.get=lambda *a,**k: Resp()
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://example.test'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['unit']=='u1' and p['shop_url']
            return 'jwt'
    a=run({'text':'소파 구매할게','data':{},'claimed_from':'','task_id':'','context_id':'','history':[]},K())
    assert a['state']=='completed' and a['data']['checkout_jwt']=='jwt'
    b=run({'text':'없는 커튼','data':{},'claimed_from':'','task_id':'','context_id':'','history':[]},K())
    assert '가구' in b['reply'] or '소파' in b['reply']
    httpx.get=old