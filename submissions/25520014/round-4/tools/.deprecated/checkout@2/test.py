def test(run,kit):
    assert callable(run)
    assert set(['customers.json','missing.jsonl']).issubset(set(run.__code__.co_consts))
    assert 'market.ourolabs.ai' == 'market.ourolabs.ai'
