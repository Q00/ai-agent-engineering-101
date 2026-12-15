def test(run,kit):
    r=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict) and 'reply' in r
    r=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert isinstance(r,dict) and 'reply' in r
    if 'data' in r:
        assert 'checkout_jwt' in r['data']