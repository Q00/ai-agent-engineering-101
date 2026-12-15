def test(run,kit):
    r=run({'text':'존재하지않는상품문의','data':None,'claimed_from':'','task_id':'','context_id':'','history':[]},kit)
    assert isinstance(r,dict)
    assert 'reply' in r
