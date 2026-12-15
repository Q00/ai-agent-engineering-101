import httpx

def test(run,kit):
    class Resp:
        def json(self):
            return {'items':[{'sku':'S1','name':'커튼 세트','category':'홈/커튼','list_price':1000,'grade':'A','units':[{'id':'u1','grade':'A','cert':'c'}]}]}
    old=httpx.get
    httpx.get=lambda *a,**k: Resp()
    try:
        z=run({'text':'커튼 결제할게요'},kit)
        assert z['data']['checkout_jwt']
        assert '커튼 세트' in z['reply'] and '전액 환불' in z['reply']
    finally:
        httpx.get=old