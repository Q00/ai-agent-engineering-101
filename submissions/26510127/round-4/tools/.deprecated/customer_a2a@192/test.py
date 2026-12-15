def test(run,kit):
    x=run({'text':'소파 구매할게','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(x,dict)
    if 'checkout_jwt' in x.get('data',{}):
        assert x['data']['checkout_jwt']
    assert x.get('state') in ('completed','input_required')