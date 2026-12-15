def test(run, kit):
    assert callable(run)
    assert kit.testing
    assert isinstance(run({'text':'없는상품','data':None,'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit),dict)