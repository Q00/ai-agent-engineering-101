def test(run,kit):
    assert run({'text':'문의','data':{}},kit)['state']=='completed'
    assert run({'text':'구매','data':{'intent':'buy'}},kit)['state']=='completed'
    r=run({'text':'구매','data':{'intent':'cancel'}},kit); assert r['state']=='rejected' and r.get('reply')
    r=run({'text':'가격만','data':{'intent':'buy'}},kit); assert r['state']=='rejected' and r.get('reply')
    r=run({'text':'문의','data':[]},kit); assert r['state']=='rejected' and r.get('reply')
