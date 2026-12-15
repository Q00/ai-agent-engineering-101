def test(run,kit):
    r=run({'text':'커튼 구매할게','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert r.get('state')=='completed'
    assert 'data' in r and 'checkout_jwt' in r['data']
    assert '마감' in r['reply'] and '전액 환불' in r['reply']
    assert r['data']['checkout_jwt'].count('.')==2