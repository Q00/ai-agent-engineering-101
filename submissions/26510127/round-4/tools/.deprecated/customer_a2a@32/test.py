def test(run,kit):
    assert kit.testing
    r=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in r
    if 'checkout_jwt' in str(r):
        d=r.get('data',{}); assert d.get('checkout_jwt')
