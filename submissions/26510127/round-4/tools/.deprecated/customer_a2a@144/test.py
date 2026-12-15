def test(run, kit):
    kit.testing=True
    r=run({'text':'소파 구매할게요','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict)
    assert 'reply' in r
    if 'checkout_jwt' in r.get('data',{}):
        assert r['data']['checkout_jwt']
