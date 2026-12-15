def test(run, kit):
    r=run({'text':'소파 구매할게'},kit)
    assert isinstance(r,dict)
    assert r.get('state') in ('completed','input_required')
    if r.get('data'):
        assert 'checkout_jwt' in r['data']
        assert isinstance(r['data']['checkout_jwt'],str) and r['data']['checkout_jwt']
