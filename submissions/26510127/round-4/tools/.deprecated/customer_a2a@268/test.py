def test(run, kit):
    r=run({'text':'소파 구매할게요'},kit)
    assert isinstance(r,dict)
    assert 'state' in r
    if 'checkout_jwt' in r.get('data',{}):
        assert r['data']['checkout_jwt']
