def test(run,kit):
    x=run({},kit)
    assert 'restock' in x and 'balance' in x and 'stock' in x and 'top_needs' in x
    assert 'sleep_seconds' in x['restock'] and 'market_now' in x['restock']
    assert 'catalog' not in x
