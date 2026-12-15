def test(run, kit):
    x=run({},kit)
    assert 'catalog' in x and 'inventory' in x
