def test(run, kit):
    r=run({'text':'소파 살게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict) and 'reply' in r
    r=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert 'reply' in r
