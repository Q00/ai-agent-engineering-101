def test(run,kit):
    out=run({'text':'소파 구매할게요','data':'','claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    assert out.get('state') in ('completed','input_required','rejected')
    if out.get('data') is not None:
        assert isinstance(out['data'],dict)
        assert 'checkout_jwt' in out['data']
