def test(run, kit):
    r=run({'skus':[],'qty':1},kit)
    assert isinstance(r,dict) and r.get('ok') is False
    r=run({'skus':['TESTSKU'],'qty':1,'live':True,'expected_sale_price':100},kit)
    assert isinstance(r,dict) and r.get('ok') is False
