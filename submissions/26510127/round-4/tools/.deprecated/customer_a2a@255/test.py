def test(run,kit):
    import httpx
    class R:
        def raise_for_status(self):pass
        def json(self):return {'inventory':[{'sku':'S1','product_name':'포근 소파','category':'가구/소파','unit_id':'U1','grade':'A','list_price':1000,'cert':'C'}]}
    old=httpx.get;httpx.get=lambda *a,**k:R()
    try:
        a=run({'text':'소파 있어요?'},kit);assert '600' in a['reply'] and '전액 환불' in a['reply']
        b=run({'text':'소파 결제할게요'},kit);assert b['data']['checkout_jwt']
        c=run({'text':'없는 굴비 있나요?'},kit);assert '가구/소파' in c['reply']
    finally:httpx.get=old