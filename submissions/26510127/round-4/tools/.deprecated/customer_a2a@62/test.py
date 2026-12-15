def test(run,kit):
    assert kit.testing
    r=run({'text':'소파 구매할게요','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict) and r.get('state')=='completed'
    if r.get('data'):
        assert 'checkout_jwt' in r['data']
