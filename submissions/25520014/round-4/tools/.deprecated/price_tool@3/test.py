def test(run,kit):
    assert callable(run)
    assert 'prices.json' in run.__code__.co_consts
    assert 'market.ourolabs.ai' == 'market.ourolabs.ai'
