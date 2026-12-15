def test(run, kit):
    assert kit.testing
    out=run({'text':'소파 구매','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    if out.get('data'):
        p=out['data']['checkout_jwt']
        assert p
