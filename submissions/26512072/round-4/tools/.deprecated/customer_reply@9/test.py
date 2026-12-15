def test(run,kit):
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 x=run({'text':'재고 있나요?'},kit)
 assert x.get('defer') or x.get('state')=='input_required'
