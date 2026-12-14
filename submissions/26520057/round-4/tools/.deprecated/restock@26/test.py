def test(run, kit):
    r=run({'budget':0},kit)
    assert isinstance(r,dict) and 'open' in r
    if r['open']: assert r['spent']==0
