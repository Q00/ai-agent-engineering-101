def test(run, kit):
    x=run({'paths':['/api/chain','/api/inventory']},kit)
    assert isinstance(x,dict)
    assert all(isinstance(v,dict) for v in x.values())
