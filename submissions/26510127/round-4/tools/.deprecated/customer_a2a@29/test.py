def test(run, kit):
    r=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict)
    assert 'state' in r
    if r.get('data'):
        assert 'checkout_jwt' in r['data']
        assert '소파' in r.get('reply','') or '카테고리' in r.get('reply','')
