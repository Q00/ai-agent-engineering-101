def test(run, kit):
    assert run({'skus':[],'qty':1},kit).get('ok') is False
    assert run({'skus':['G159be1f8','G08f8a849'],'qty':1},kit).get('ok') is False
    assert run({'skus':['G159be1f8'],'qty':0},kit).get('ok') is False
    assert run({'skus':['G159be1f8'],'qty':21},kit).get('ok') is False
    assert run({'skus':['G159be1f8'],'qty':1,'live':True,'expected_sale_price':999999,'owner_authorization':{'approved':False}},kit).get('ok') is False