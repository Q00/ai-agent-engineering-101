def test(run,kit):
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'쌀 5kg 있어요?'},kit); assert 'checkout_jwt' in r.get('data',{})
 r=run({'text':'취나물 있어요?'},kit); assert 'checkout_jwt' in r.get('data',{})