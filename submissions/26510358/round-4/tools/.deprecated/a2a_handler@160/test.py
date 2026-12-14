import httpx

def test(run,kit):
    class Resp:
        status_code=200
        def json(self):
            return {'inventory':[{'unit_id':'u1','sku':'s1','item':'둥굴레차','name':'둥굴레차','grade':'B','price':1200,'shelf_life':'7일'},{'unit_id':'u2','sku':'s2','item':'섬유유연제','name':'섬유유연제','grade':'A','price':3000,'shelf_life':'30일'}]}
    old=httpx.get; httpx.get=lambda *a,**k: Resp()
    class K:
        market='https://market.ourolabs.ai'
        def token(self,r): return 't'
        def sign_jwt(self,p,r): return 'signed'
    try:
        r=run({'text':'둥굴레차와 섬유유연제','context_id':'mix'},K())
        assert r['state']=='completed' and len(r['data']['checkouts'])==2
        r=run({'text':'계란 10구는 필요없고 둥굴레차','context_id':'mix'},K())
        assert isinstance(r,dict) and 'state' in r
        r=run({'text':'무관한 요청','context_id':'new'},K())
        assert r['state']=='input_required'
        class Broken:
            market='https://market.ourolabs.ai'
        r=run({'text':'둥굴레차','context_id':'broken'},Broken())
        assert isinstance(r,dict) and 'reply' in r
    finally:
        httpx.get=old
