def test(run, kit):
    x=run({'text':'커튼 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in x
    if x.get('data'):
        assert 'checkout_jwt' in x['data']
    y=run({'text':'없는상품 문의','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert 'reply' in y