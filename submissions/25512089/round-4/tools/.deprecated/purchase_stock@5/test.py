def test(run, kit):
    q=run({'skus':['G08f8a849'],'qty':1,'live':False},kit)
    assert q['ok'] and q['mode']=='quote'
    assert q['total'] <= 11294
    bad=run({'skus':['G08f8a849'],'qty':1,'live':True,'expected_sale_price':13228,'owner_authorization':{'approved':False}},kit)
    assert not bad['ok'] and 'approval' in bad['error']
    low=run({'skus':['G08f8a849'],'qty':1,'live':True,'expected_sale_price':100,'owner_authorization':{'approved':True,'sku':'G08f8a849','qty':1}},kit)
    assert not low['ok']
