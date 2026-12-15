def test(run, kit):
    class Resp:
        def json(self):
            return {'inventory':[{'sku':'S1','name':'겨울 소파','category':'가구/소파','unit_id':'u1','grade':'A','list_price':1000,'cert':{'x':1}}]}
    class H:
        def __call__(self,*a,**k): return Resp()
    import logic
    old=logic.httpx.get; logic.httpx.get=H()
    try:
        out=run({'text':'소파 살게'},kit)
        assert out['state']=='completed' and 'checkout_jwt' in out['data']
        assert 'S1' in out['reply'] and '전액 환불' in out['reply']
    finally: logic.httpx.get=old