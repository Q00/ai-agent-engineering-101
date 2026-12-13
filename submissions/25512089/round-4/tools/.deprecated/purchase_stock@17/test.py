def test(run, kit):
    x=run({'skus':['TESTSKU'],'qty':1,'live':False},kit)
    assert x.get('ok') is True and x.get('live') is False
    y=run({'skus':['TESTSKU'],'qty':1,'live':True,'expected_sale_price':999,'owner_authorization':'{"sku":"OTHER","qty":1,"max_total":9999}'},kit)
    assert y.get('ok') is False
    return True
