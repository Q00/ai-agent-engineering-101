def test(run, kit):
    out=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    assert 'reply' in out
    if 'data' in out: assert 'checkout_jwt' in out['data']
    out2=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert 'reply' in out2