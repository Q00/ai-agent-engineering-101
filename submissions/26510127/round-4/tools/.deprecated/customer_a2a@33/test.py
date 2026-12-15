def test(run, kit):
    out=run({'text':'없는상품','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict) and 'reply' in out
    out=run({'text':'소파 구매할게요','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict) and 'reply' in out
    if 'data' in out: assert 'checkout_jwt' in out['data']