def test(run, kit):
    r = run({'text':'이 상품을 구매하고 싶습니다','data':{},'task_id':'t1'}, kit)
    assert r['state'] == 'rejected'
    assert r['reason'] == 'offer_gateway_verification_failed'
    r = run({'text':'상품이 있나요?','data':{},'task_id':'t2'}, kit)
    assert r['state'] == 'completed'
    assert '판매가 일시 중지' in r['reply']
