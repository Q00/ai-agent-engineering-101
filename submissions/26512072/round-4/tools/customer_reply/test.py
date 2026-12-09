def test(run,kit):
 r=run({'text':'쌀 5kg 또는 5kg 백미 있나요?'},kit); assert not r.get('defer')
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'찌개용 장류 있나요?'},kit); assert not r.get('defer')