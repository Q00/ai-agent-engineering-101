def test(run, kit):
    import json
    r=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict)
    assert 'reply' in r or 'data' in r
    if 'data' in r:
        assert 'checkout_jwt' in r['data']
