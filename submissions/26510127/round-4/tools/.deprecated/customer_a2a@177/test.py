def test(run,kit):
    assert callable(run)
    assert kit.testing is True
    assert kit.market.startswith('https://')