def test(run,kit):
    r=run({'list':True},kit)
    assert 'shops' in r
    r=run({'name':'zzz'},kit)
    assert 'shops' in r
