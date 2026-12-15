def test(run, kit):
    x=run({'op':'demand'},kit)
    assert isinstance(x,list)
