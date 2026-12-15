def test(run, kit):
    r=run({'text':'소파 사고 싶어요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict) and 'reply' in r
    r=run({'text':'없는상품 결제','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert isinstance(r,dict)
