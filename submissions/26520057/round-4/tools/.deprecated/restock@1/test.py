def test(run, kit):
    r=run({'reserve':100000,'max_items':5},kit)
    assert isinstance(r,dict)
