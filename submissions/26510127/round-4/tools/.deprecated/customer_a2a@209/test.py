def test(run, kit):
    import json
    x=run({'text':'소파 구매 동의','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in x
    if 'data' in x:
        assert 'checkout_jwt' in x['data']
        assert isinstance(x['data']['checkout_jwt'],str) and x['data']['checkout_jwt']
