import httpx
def test(run,kit):
    class R:
        def json(self): return {'inventory':[{'sku':'S1','name':'고급 소파','qty':2,'grade':'A','list_price':1000,'unit':'u1','cert':'c1'}]}
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        a=run({'text':'소파 보여줘'},kit); assert '소파' in a['reply'] and '600' in a['reply'] and '전액 환불' in a['reply']
        b=run({'text':'소파 결제할게요'},kit); assert b['data']['checkout_jwt']
    finally: httpx.get=old