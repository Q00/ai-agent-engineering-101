def test(run, kit):
    r=run({'text':'소파 사고 싶어요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(r,dict) and 'reply' in r
    assert '마감 정리 세일' in r['reply']
    assert '전액 환불' in r['reply']
    r2=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert '현재 보유 카테고리' in r2['reply']