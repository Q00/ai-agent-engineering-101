def test(run,kit):
 r=run({'text':'쌀 있나요?','context_id':'a'},kit); assert 'checkout_jwt' not in r.get('data',{})
 r=run({'text':'쌀 살게요','context_id':'b'},kit); assert r.get('data',{}).get('checkout_jwt')
 r=run({'text':'결제는 보류','context_id':'c'},kit); assert 'checkout_jwt' not in r.get('data',{})