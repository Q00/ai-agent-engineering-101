def test(run,kit):
 r=run({'text':'커피 있어요?'},kit); assert not r.get('defer')
 assert run({'text':'환불 요청'},kit)=={'defer':True}