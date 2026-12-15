def test(run,kit):
    r=run({'text':'없는상품','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert '현재 보유 카테고리' in r['reply']
    r=run({'text':'결제','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in r
    if 'checkout_jwt' in r.get('data',{}): assert r['data']['checkout_jwt']
