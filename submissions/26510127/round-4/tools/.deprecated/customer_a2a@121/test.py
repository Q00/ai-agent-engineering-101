def test(run, kit):
    out=run({'text':'소파 있나요?','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict) and 'reply' in out
    if out.get('data'):
        assert 'checkout_jwt' in out['data']
    out2=run({'text':'없는물건xyz','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert 'reply' in out2
