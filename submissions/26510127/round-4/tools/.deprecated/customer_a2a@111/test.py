def test(run,kit):
    out=run({'text':'소파 구매할게요','data':{},'task_id':'t'},kit)
    assert isinstance(out,dict) and 'reply' in out
    assert '마감 정리 세일' in out['reply']
    assert '전액 환불' in out['reply']