def test(run,kit):
 x=run({'text':'환불 요청'},kit)
 assert x.get('defer') is True
 x=run({'text':'전혀 관계없는 내용'},kit)
 assert x.get('defer') is True
