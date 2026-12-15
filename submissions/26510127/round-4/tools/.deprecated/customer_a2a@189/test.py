import types

def test(run,kit):
    import httpx
    class R:
        def json(self): return {'inventory':[{'sku':'S1','unit_id':'u1','product_name':'파란 소파','category':'가구/소파','grade':'A','list_price':1000,'cert':'c1'},{'sku':'S1','unit_id':'u2','product_name':'파란 소파','category':'가구/소파','grade':'B','list_price':1000}]}
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        k=types.SimpleNamespace(market='https://market.ourolabs.ai',name='chaewoonee',shop_url='https://shop',token=lambda r:'t',sign_jwt=lambda p,r:'JWT')
        a=run({'text':'소파 결제할게요'},k); assert a['data']['checkout_jwt']=='JWT' and '파란 소파' in a['reply'] and '600' in a['reply'] and '전액 환불' in a['reply']
        assert '현재 보유 카테고리' in run({'text':'없는 물건'},k)['reply']
    finally: httpx.get=old