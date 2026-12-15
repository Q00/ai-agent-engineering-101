def test(run, kit):
    assert callable(run)
    assert kit.testing
    out=run({'text':'없는상품','data':None,'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict) and 'reply' in out
