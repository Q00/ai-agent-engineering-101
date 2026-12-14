def test(run, kit):
    x=run({'op':'catalog'},kit)
    assert isinstance(x,(dict,list))
