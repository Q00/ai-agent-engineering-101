def test(run,kit):
 x=run({'text':'결제서 보내주세요'},kit); assert x['checkout'] is None
 x=run({'text':'안녕하세요'},kit); assert x['checkout'] is None
