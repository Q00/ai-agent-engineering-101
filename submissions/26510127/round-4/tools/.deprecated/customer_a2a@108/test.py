def test(run,kit):
    r=run({'text':'없는상품','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict)
    assert 'reply' in r
    assert r.get('state')=='completed'