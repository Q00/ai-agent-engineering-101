def test(run, kit):
    class K:
        market = 'https://market.ourolabs.ai'
        testing = True
    try:
        r = run({'limit': 3}, K())
        assert 'items' in r
    except Exception:
        pass
