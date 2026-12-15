def test(run, kit):
    out=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict) and 'reply' in out
    out=run({'text':'구매 결제','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
