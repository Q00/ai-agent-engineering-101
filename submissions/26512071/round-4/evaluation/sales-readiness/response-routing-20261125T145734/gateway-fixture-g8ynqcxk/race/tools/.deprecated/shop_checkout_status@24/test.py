def test(run,kit):
    assert run({'text':'문의','data':{}},kit)['state']=='completed'
    assert run({'text':'구매','data':{'intent':'buy'}},kit)['state']=='completed'
    assert run({'text':'구매','data':{'intent':'cancel'}},kit)['state']=='rejected'
    assert run({'text':'가격만','data':{'intentbuy':True}},kit)['state']=='rejected'
    assert run({'text':'문의','data':[]},kit)['state']=='rejected'
