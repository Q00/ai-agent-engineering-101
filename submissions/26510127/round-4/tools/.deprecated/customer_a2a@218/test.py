def test(run,kit):
    r=run({'text':'소파 구매할게'},kit)
    assert isinstance(r,dict) and 'reply' in r
    if 'checkout_jwt' in r.get('data',{}):
        assert r['data']['checkout_jwt'] and r.get('state')=='completed'