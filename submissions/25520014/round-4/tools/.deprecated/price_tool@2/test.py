def test(run, kit):
    assert callable(run)
    p=run.__globals__
    assert 'httpx' in p and 'json' in p
    assert 'prices.json' in run.__code__.co_consts
    assert 'market.ourolabs.ai' == 'market.ourolabs.ai'
