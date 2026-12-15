def test(run,kit):
    out=run({'text':'소파 구매할게'},kit)
    assert out['state']=='completed'
    assert 'checkout_jwt' in out['data']
    assert '전액 환불' in out['reply']