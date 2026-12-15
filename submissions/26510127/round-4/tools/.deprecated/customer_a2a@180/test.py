def test(run, kit):
    r=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in r
    assert 'state' in r
    assert kit.testing
