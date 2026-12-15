def test(run, kit):
    assert kit.testing
    assert callable(run)
    out=run({'text':'없는상품','data':None,'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    assert out.get('state') in ('completed','input_required')
