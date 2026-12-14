def test(run,kit):
    q=run({'skus':['X'],'qty':1},kit)
    assert q['ok'] and q['mode']=='quote' and q['status']==402
    bad=run({'skus':['X'],'qty':1,'live':True,'expected_sale_price':100,'owner_authorization':'{}'},kit)
    assert not bad['ok']
    invalid=run({'skus':['X'],'qty':0},kit)
    assert not invalid['ok']
    mismatch=run({'skus':['X'],'qty':1,'live':True,'expected_sale_price':100,'owner_authorization':'{"approved":true,"sku":"Y","qty":1,"max_total":10}'},kit)
    assert not mismatch['ok']