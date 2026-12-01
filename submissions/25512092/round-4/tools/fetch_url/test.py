def test(run, kit):
    class K:
        market = 'https://market.ourolabs.ai'
        testing = True
        def token(self, role):
            return 'x'
    r = run({'url': 'bad'}, K())
    assert 'error' in r
