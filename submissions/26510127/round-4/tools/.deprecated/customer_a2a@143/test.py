def test(run, kit):
    out=run({'text':'소파 구매할게요','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    assert 'reply' in out
    if 'data' in out:
        p=out['data']['checkout_jwt']
        assert p
