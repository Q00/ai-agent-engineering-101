def test(run,kit):
    out=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    assert out.get('state') in ('completed','input_required','rejected')
    if 'data' in out and 'checkout_jwt' in out['data']:
        assert isinstance(out['data']['checkout_jwt'],str) and out['data']['checkout_jwt']
    assert 'reply' in out