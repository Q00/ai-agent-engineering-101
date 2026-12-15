def test(run, kit):
    class Resp:
        def json(self):
            return {'inventory':[{'sku':'SKU1','name':'겨울 소파','category':'가구/소파','list_price':1000,'grade':'A','unit_id':'u1','cert':'c1'}]}
    old=__import__('httpx').get
    __import__('httpx').get=lambda *a,**k: Resp()
    try:
        x=run({'text':'소파 구매할게','task_id':'t1'},kit)
        assert x['state']=='completed' and 'checkout_jwt' in x['data']
        y=run({'text':'없는 상품'},kit)
        assert '현재 보유 카테고리' in y['reply']
    finally: __import__('httpx').get=old