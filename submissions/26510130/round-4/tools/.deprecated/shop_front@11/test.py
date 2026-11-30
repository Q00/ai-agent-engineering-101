def test(run,kit):
 assert run({'text':'기타 문의'},kit)=={'defer':True}
 assert run({'setup':True},kit)['ok'] is True
