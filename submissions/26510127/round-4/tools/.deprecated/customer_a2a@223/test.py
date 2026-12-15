def test(run, kit):
    import json
    calls=[]
    class R:
        def json(self):
            return {'inventory':[{'sku':'S1','name':'포근 소파','category':'가구/거실','grade':'A','list_price':1000,'qty':2,'unit_id':'U1','cert':'C1'}]}
    def fake_get(*a,**k):
        calls.append(a[0]); return R()
    import httpx
    old=httpx.get; httpx.get=fake_get
    try:
        x=run({'text':'소파 있나요?','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
        assert len(calls)==1 and '소파' in x['reply'] and '600' in x['reply']
        y=run({'text':'소파 결제할게요','data':{},'claimed_from':'','task_id':'t2','context_id':'c','history':[]},kit)
        assert len(calls)==2 and 'checkout_jwt' in y['data']
        z=run({'text':'없는 굴비','data':{},'claimed_from':'','task_id':'t3','context_id':'c','history':[]},kit)
        assert len(calls)==3 and '현재 보유 카테고리' in z['reply']
    finally: httpx.get=old