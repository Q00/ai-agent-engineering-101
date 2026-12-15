def test(run, kit):
    r=run({'text':'커튼 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict)
    assert r.get('state') in ('completed','input_required')
    if r.get('data'):
        assert 'checkout_jwt' in r['data']
    r2=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert isinstance(r2,dict)