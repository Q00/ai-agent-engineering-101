def test(run,kit):
 assert run({'text':'안녕하세요'},kit)['ok']
 assert 'error' in run({'text':''},kit)
