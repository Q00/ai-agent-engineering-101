def test(run, kit):
    assert run({'skus':[],'qty':1,'live':False}, kit).get('ok') is False
    assert run({'skus':['TESTSKU'],'qty':0,'live':False}, kit).get('ok') is False
    assert run({'skus':['TESTSKU'],'qty':21,'live':False}, kit).get('ok') is False
    assert run({'skus':['TESTSKU'],'qty':1,'live':True,'owner_authorization':'{}','expected_sale_price':100}, kit).get('ok') is False