def test(run,kit):
 r=run({'text':'소파 구매할게요'},kit); assert isinstance(r,dict) and 'reply' in r; assert r.get('data',{}).get('checkout_jwt',True)