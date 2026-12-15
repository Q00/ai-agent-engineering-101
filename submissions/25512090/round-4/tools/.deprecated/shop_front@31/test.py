def test(run, kit):
    class K:
        market = 'https://market.ourolabs.ai'
        shop_url = 'https://example.invalid'
        def token(self, role):
            return 'x'
        def address(self, role):
            return '0x0'
        def sign_jwt(self, p, role):
            return 'jwt'
    r = run({'text': '생수 뭐 있어요'}, K())
    assert isinstance(r, dict)
    assert 'reply' in r and 'state' in r
    return True
