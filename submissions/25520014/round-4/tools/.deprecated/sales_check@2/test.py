def test(run,kit):
    assert callable(run)
    assert 'sales.jsonl' in run.__code__.co_consts
    assert 'sales_cursor.json' in run.__code__.co_consts
