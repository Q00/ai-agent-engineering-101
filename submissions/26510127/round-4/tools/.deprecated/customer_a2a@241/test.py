def test(run,kit):
 out=run({'text':'소파 구매할게요'},kit)
 assert out.get('data',{}).get('checkout_jwt')
 assert out.get('state')=='completed'