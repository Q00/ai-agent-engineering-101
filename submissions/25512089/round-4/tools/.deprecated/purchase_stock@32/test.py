def test(run, kit):
    assert run({'skus':[]},kit).get('ok') is False
    assert run({'skus':['X'],'qty':0},kit).get('ok') is False
    assert run({'skus':['X'],'qty':1,'live':False},kit).get('mode')=='quote'
    assert run({'skus':['X'],'qty':1,'live':True,'expected_sale_price':100},kit).get('ok') is False
