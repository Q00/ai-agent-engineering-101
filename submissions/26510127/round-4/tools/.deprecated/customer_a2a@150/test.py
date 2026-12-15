def test(run,kit):
    x=run({'text':'소파 구매할게요'},kit)
    assert x['state']=='completed'
    if 'checkout_jwt' in x.get('data',{}): assert x['data']['checkout_jwt']
