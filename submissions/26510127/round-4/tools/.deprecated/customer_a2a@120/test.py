def test(run, kit):
    out=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in out
    assert out.get('state') in ('completed','input_required')
