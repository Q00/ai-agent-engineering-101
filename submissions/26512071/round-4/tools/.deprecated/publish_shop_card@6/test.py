def test(run,kit):
    r=run({},kit)
    assert r.get('ok') is True
    assert r.get('path')=='card.json'
    assert r.get('products')==0
    assert run({'x':1},kit).get('error')=='unexpected_arguments'
