def test(run,kit):
 assert run({'check':True},kit)['ok']
 assert run({'text':'안녕하세요'},kit)['ok']
