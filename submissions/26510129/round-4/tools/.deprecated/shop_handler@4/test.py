def test(run,kit):
    a=run({'text':'안녕하세요, 지금 뭐 팔아요?','data':{},'task_id':'t1'},kit)
    assert 'reply' in a and a['state']=='completed'
    assert '찾으신 품목은 현재 재고가 없습니다' not in a['reply']
    b=run({'text':'우유를 사고 싶어요','data':{},'task_id':'t2'},kit)
    assert 'reply' in b and b['state']=='completed'
