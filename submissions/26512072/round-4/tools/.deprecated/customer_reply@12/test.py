def test(run,kit):
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 assert run({'text':'총각김치는 원하지 않습니다. 포기김치 구매'},kit)=={'defer':True}
 x=run({'text':'재고 있나요?'},kit)
 assert x.get('defer') or x.get('state')=='input_required'
