def test(run,kit):
    r=run({'text':'소파 결제 진행','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert kit.testing
    assert 'state' in r
    if 'data' in r:
        assert 'checkout_jwt' in r['data']