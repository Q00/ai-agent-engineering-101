def test(run, kit):
    x=run({},kit)
    assert isinstance(x,dict)
    assert any(k.endswith('.json') or k.endswith('.md') for k in x)
