def test(run, kit):
    r=run({'skus':['G00b8acf0'],'qty':2,'budget':100000,'max_items':1,'max_ratio':0.92},kit)
    assert isinstance(r,dict)
    assert r.get('closed') is True or 'bought' in r
