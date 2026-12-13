def test(run, kit):
    assert run({'skus':['A','B'],'qty':1,'live':False},kit)['ok'] is False
    assert run({'skus':'A','qty':0,'live':False},kit)['ok'] is False
    r=run({'skus':'A','qty':1,'live':False},kit)
    assert r['ok'] is True and r['live'] is False
