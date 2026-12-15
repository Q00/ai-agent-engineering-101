def test(run,kit):
    r=run({'text':'없는상품','data':None,'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in r
    r=run({'text':'구매','data':None,'claimed_from':'','task_id':'t2','context_id':'c','history':[]},kit)
    assert 'reply' in r
