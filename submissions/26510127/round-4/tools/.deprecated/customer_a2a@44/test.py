def test(run,kit):
    assert kit.testing
    r=run({'text':'소파 구매하고 결제할게요'},kit)
    assert 'reply' in r
    if 'checkout_jwt' in r.get('data',{}): assert r['data']['checkout_jwt']
