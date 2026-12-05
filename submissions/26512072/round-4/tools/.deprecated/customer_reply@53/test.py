def test(run,kit):
 r=run({'text':'생삼겹살 500g B등급 있나요?'},kit)
 assert not r.get('defer')
 r=run({'text':'환불 요청'},kit)
 assert r=={'defer':True}