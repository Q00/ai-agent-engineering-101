def test(run,kit):
    class K:
        shop_url='https://example.invalid'
        testing=True
    r=run({},K())
    assert 'card_error' in r or 'rpc_error' in r, r
    return {'ok':True}
