def test(run, kit):
    r=run({'text':'커튼 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict) and 'reply' in r
    if 'checkout_jwt' in r.get('data',{}): assert r['data']['checkout_jwt']
    r2=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert 'reply' in r2