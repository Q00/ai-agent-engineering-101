def test(run, kit):
    x=run({},kit)
    assert 'inventory' in x and 'restock' in x
