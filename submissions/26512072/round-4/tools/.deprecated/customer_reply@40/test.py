def test(run,kit):
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 for text in ['쌀 5kg 있어요?','취나물 있어요?','키친타올 걸이 있어요?','침대패드 있어요?']:
  r=run({'text':text},kit);assert 'checkout_jwt' in r.get('data',{}), (text,r)
