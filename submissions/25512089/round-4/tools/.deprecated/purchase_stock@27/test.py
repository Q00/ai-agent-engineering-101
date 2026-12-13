def test(run, kit):
    a=run({'skus':['G159be1f8'],'qty':1},kit)
    assert a['ok'] is True and a['live'] is False
    b=run({'skus':['G159be1f8','G08f8a849'],'qty':1},kit)
    assert b['ok'] is False
    c=run({'skus':['G159be1f8'],'qty':1,'live':True,'expected_sale_price':999999,'owner_authorization':{'approved':False,'sku':'G159be1f8','qty':1,'max_total':999999}},kit)
    assert c['ok'] is False