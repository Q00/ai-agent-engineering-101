def test(run, kit):
    out=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    assert 'reply' in out or 'data' in out
    if 'data' in out:
        j=out['data']['checkout_jwt']
        assert isinstance(j,str) and j.count('.')==2
