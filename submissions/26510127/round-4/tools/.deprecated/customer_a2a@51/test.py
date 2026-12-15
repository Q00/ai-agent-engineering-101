def test(run, kit):
    import json
    class Resp:
        def json(self):
            return {'inventory':[{'sku':'S1','name':'테스트 소파','category':'가구/소파','grade':'A','list_price':1000,'unit_id':'u1','cert':'c1'}]}
    import httpx
    old=httpx.get
    httpx.get=lambda *a,**k: Resp()
    try:
        out=run({'text':'소파 구매할게요'},kit)
        assert out.get('data',{}).get('checkout_jwt')
        assert out['state']=='completed'
    finally: httpx.get=old