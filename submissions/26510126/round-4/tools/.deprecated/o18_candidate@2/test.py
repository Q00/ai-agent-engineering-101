def test(run,kit):
 assert run({'text':'결제서 보내주세요'},kit)['checkout'] is None
 assert run({'text':'안녕하세요'},kit)['checkout'] is None
