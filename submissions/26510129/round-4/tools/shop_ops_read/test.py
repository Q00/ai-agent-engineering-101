def test(run,kit):
    x=run({},kit)
    assert 'restock' in x and 'balance' in x and 'stock' in x and 'top_needs' in x
    assert 'catalog' not in x
