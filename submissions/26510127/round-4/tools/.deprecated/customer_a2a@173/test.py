def test(run,kit):
    r=run({'text':'소파 구매 checkout','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in r
    if 'checkout_jwt' in r.get('data',{}):
        assert r['data']['checkout_jwt']
