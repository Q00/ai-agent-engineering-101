def test(run, kit):
    r = run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]}, kit)
    assert isinstance(r, dict)
    assert 'reply' in r
    assert r.get('state') in ('completed','input_required')
