def test(run,kit):
    assert kit.testing is True
    r=run({'data':{'sku':'bad','grade':'B','qty':1}},kit)
    assert r['state']=='rejected'
    r=run({'data':{'sku':'G12345678','grade':'B','qty':1,'price':3000,'offer':2999}},kit)
    assert r['state']=='rejected'
