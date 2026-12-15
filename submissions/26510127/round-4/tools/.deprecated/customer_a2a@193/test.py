def test(run,kit):
    x=run({'text':'커튼 보여줘','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in x
    y=run({'text':'커튼 결제할게요','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert 'reply' in y
    if y.get('state')=='completed':
        assert 'checkout_jwt' in y.get('data',{})