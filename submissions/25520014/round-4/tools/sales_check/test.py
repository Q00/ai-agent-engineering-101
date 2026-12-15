def test(run,kit):
    assert callable(run)
    consts=run.__code__.co_consts
    assert 'sales.jsonl' in consts
    assert 'sales_cursor.json' in consts
    assert 'customers.json' in consts
