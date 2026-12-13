def test(run, kit):
    a=run({'skus':[],'qty':1,'live':False},kit)
    assert a['ok'] is False
    b=run({'skus':['G159be1f8'],'qty':0,'live':False},kit)
    assert b['ok'] is False
    c=run({'skus':['G159be1f8'],'qty':21,'live':False},kit)
    assert c['ok'] is False
    return {'validation':'passed'}
