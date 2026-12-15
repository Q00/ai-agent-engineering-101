def test(run,kit):
    assert kit.testing
    r=run({'text':'커튼 사고 싶어요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in r
    r=run({'text':'없는상품 결제','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert 'reply' in r
