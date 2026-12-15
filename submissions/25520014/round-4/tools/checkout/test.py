def test(run,kit):
    assert callable(run)
    consts=run.__code__.co_consts
    assert 'customers.json' in consts
    assert 'missing.jsonl' in consts
    assert 'prices.json' in consts
