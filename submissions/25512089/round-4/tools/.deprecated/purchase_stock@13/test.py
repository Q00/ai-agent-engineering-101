def test(run, kit):
    assert run({'skus':[],'qty':1,'live':True},kit).get('ok') is False
    assert run({'skus':['TESTSKU'],'qty':0},kit).get('ok') is False
    assert run({'skus':['TESTSKU'],'qty':1,'live':True,'expected_sale_price':1000,'owner_authorization':'{}'},kit).get('ok') is False
    c=run({'skus':['TESTSKU'],'qty':1},kit)
    assert isinstance(c,dict) and c.get('mode') in ('quote',None)
