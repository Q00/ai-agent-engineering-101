def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'items':[{'sku':'S1','unit_id':'u1','product_name':'포근한 소파','category':'가구/소파','grade':'A','list_price':1000,'cert':'C'}]}
    calls=[]
    old=__import__('httpx').get
    __import__('httpx').get=lambda *a,**kw: (calls.append((a,kw)) or Resp())
    try:
        kit.testing=True
        a=run({'text':'소파 있나요?'},kit)
        assert len(calls)==1 and '소파' in a['reply'] and '600' in a['reply']
        b=run({'text':'소파 결제할게요'},kit)
        assert len(calls)==2 and b['data']['checkout_jwt']
        assert b['state']=='completed'
        c=run({'text':'없는 과자'},kit)
        assert '현재 보유 카테고리' in c['reply']
    finally:
        __import__('httpx').get=old