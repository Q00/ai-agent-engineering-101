def test(run, kit):
    calls=[]
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'고급 소파','category':'가구/소파','grade':'A','list_price':1000,'unit_id':'u1','cert':'c1'}]}
    old=__import__('httpx').get
    __import__('httpx').get=lambda *a,**k:(calls.append(a[0]) or Resp())
    try:
        out=run({'text':'소파 사고 싶어요','task_id':'t1'},kit)
        assert len(calls)==1 and out['state']=='input_required'
        assert '고급 소파' in out['reply'] and '600 credits' in out['reply']
        out=run({'text':'소파 결제할게요','task_id':'t2'},kit)
        assert len(calls)==2 and 'checkout_jwt' in out['data']
        assert out['data']['checkout_jwt']
    finally: __import__('httpx').get=old