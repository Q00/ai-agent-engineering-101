def test(run, kit):
    assert callable(run)
    kit.testing=True
    out=run({'text':'없는 상품','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
