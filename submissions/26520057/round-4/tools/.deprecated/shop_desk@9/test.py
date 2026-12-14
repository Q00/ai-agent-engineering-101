def test(run,kit):
    r=run({'text':'생수 G00b8acf0 2팩, 예산 7000원','claimed_from':'test'},kit)
    assert r.get('state')=='completed'
    assert 'checkout_jwt' in r.get('reply','') or '보유하고 있지' in r.get('reply','')
