import json, httpx

def test(run, kit):
    class R:
        def json(self): return {'inventory':[{'sku':'S1','product_name':'커튼','category':'홈','unit_id':'U1','grade':'A','list_price':1000,'cert':'C1','in_stock':True}]}
    old=httpx.get
    httpx.get=lambda *a,**k:R()
    try:
        out=run({'text':'커튼 구매할게요','task_id':'t1'},kit)
        assert out['state']=='completed' and 'checkout_jwt' in out['data']
        p=out['data']['checkout_jwt']; assert isinstance(p,str) and p
        info=run({'text':'커튼 얼마예요?'},kit)
        assert '커튼' in info['reply'] and '마감 정리 세일' in info['reply']
        none=run({'text':'냉장고'},kit); assert '현재 재고 카테고리' in none['reply']
    finally: httpx.get=old