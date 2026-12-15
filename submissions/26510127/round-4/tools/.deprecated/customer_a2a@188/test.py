def test(run,kit):
    class R:
        def json(self): return {'inventory':[{'sku':'S1','name':'테스트 소파','category':'가구>소파','qty':1,'list_price':1000,'units':[{'id':'u1','grade':'A','cert':'c1'}]}]}
    kit.http=type('H',(),{'get':lambda s,*a,**k:R()})()
    z=run({'text':'소파 살게','task_id':'t'},kit)
    assert z['state']=='completed' and 'checkout_jwt' in z['data']
    assert z['reply'].find('600')>=0 and '전액 환불' in z['reply']
