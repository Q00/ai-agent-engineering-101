def test(run, kit):
    r=run({'skus':['G00b8acf0'],'qty':2,'budget':100000,'max_items':2,'max_ratio':0.99},kit)
    assert isinstance(r,dict)
