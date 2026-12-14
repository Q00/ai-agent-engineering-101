def test(run, kit):
    if not kit.testing: return
    out=run({'skus':['X'],'qty':2,'budget':1000,'max_items':2},kit)
    assert isinstance(out,dict)