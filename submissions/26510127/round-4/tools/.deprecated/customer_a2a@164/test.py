def test(run, kit):
    r=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict) and 'reply' in r
    if r.get('data'):
        assert 'checkout_jwt' in r['data']
