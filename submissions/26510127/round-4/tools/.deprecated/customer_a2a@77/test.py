def test(run, kit):
    out=run({'text':'소파 구매할게요','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    if out.get('data'):
        assert 'checkout_jwt' in out['data']
    assert 'reply' in out
