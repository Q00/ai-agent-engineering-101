def test(run,kit):
    r=run({'text':'생수 G00b8acf0 2팩, 네 식구, 예산 7,000원','claimed_from':'test'},kit)
    assert r.get('state')=='completed'
    assert 'checkout_jwt' in r.get('data',{}) or '보유하지' in r.get('reply','')
