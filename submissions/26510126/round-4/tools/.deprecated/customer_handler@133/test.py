def test(run,kit):
 for text in ('사과 결제서 보내주세요','둥굴레차 결제서 부탁해요',''):
  r=run({'text':text,'task_id':'test'},kit)
  assert not (r.get('data') or {}).get('checkout_jwt')
