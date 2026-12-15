def test(run,kit):
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 assert isinstance(run({'text':'계란 B등급'},kit),dict)
 assert isinstance(run({'text':'쌀 5kg 있어요?'},kit),dict)