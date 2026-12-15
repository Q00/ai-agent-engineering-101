def test(run, kit):
    r=run({'text':'소파 보여줘','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict) and 'reply' in r
    r=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert isinstance(r,dict)
    if 'data' in r:
        jwt=r['data'].get('checkout_jwt')
        assert jwt and isinstance(jwt,str)
