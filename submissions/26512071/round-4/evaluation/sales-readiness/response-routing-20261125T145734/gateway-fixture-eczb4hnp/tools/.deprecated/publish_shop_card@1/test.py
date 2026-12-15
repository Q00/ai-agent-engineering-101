def test(run, kit):
    r=run({},kit)
    assert r.get('ok') is True
    assert r.get('path')=='card.json'
    assert isinstance(r.get('products'),int)
    assert run({'x':1},kit).get('error')=='unexpected_arguments'
