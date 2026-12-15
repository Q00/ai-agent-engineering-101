def test(run, kit):
    out=run({'limit':5},kit)
    assert isinstance(out,dict)
