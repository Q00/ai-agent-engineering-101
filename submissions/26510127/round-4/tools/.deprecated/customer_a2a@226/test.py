def test(run, kit):
    out = run({'text':'소파 결제할게','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]}, kit)
    assert isinstance(out, dict)
    assert 'reply' in out
    if 'data' in out:
        p=out['data']['checkout_jwt']
        assert isinstance(p,str) and p
