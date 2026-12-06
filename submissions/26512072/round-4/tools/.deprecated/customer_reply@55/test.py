def test(run,kit):
 r=run({'text':'씻어나온 쌀 5kg 있나요?'},kit)
 assert not r.get('defer')
 r=run({'text':'환불 요청'},kit)
 assert r=={'defer':True}