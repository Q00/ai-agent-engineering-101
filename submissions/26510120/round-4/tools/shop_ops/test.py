def test(run, kit):
    x=run({'op':'card'},kit)
    assert x['roles']==['shop']
