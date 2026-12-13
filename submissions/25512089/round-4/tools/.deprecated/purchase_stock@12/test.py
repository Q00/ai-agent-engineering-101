def test(run, kit):
    a=run({'skus':[],'qty':1,'live':True,'expected_sale_price':1000},kit)
    assert a.get('ok') is False
    b=run({'skus':['TESTSKU'],'qty':0},kit)
    assert b.get('ok') is False
    c=run({'skus':['TESTSKU'],'qty':1},kit)
    assert isinstance(c,dict) and c.get('mode') in ('quote',None)