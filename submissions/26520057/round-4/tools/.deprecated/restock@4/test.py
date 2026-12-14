def test(run, kit):
    x=run({'skus':['G00b8acf0'],'qty':2,'budget':1},kit)
    assert isinstance(x,dict)