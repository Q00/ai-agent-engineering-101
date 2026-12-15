def test(run, kit):
    import json
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','product_name':'고급 소파','category':'가구>소파','list_price':1000,'grade':'A','unit_id':'u1','cert':'c1'}]}
    import httpx
    old=httpx.get
    httpx.get=lambda *a,**k: Resp()
    try:
        out=run({'text':'소파 구매할게요','task_id':'t1'},kit)
        assert out.get('data',{}).get('checkout_jwt')
        assert '소파' in out['reply'] and '전액 환불' in out['reply']
    finally: httpx.get=old