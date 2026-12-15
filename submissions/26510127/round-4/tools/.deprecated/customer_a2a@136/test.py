def test(run,kit):
    out=run({'text':'문의합니다','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    assert out.get('state')=='completed'