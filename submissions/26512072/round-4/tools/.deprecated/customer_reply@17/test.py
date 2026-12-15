def test(run,kit):
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 x=run({'text':'두부와 애호박을 찾습니다'},kit)
 assert x.get('defer') or x.get('state')=='input_required'
