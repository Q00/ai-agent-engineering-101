def test(run, kit):
    a=run({'skus':['G159be1f8'],'qty':1,'live':True,'max_total':999999,'expected_sale_price':999999},kit)
    assert a.get('ok') is False
    assert 'authorization' in a.get('error','')
    b=run({'skus':['G159be1f8'],'qty':1},kit)
    assert b.get('ok') is True
    assert b.get('mode')=='quote'