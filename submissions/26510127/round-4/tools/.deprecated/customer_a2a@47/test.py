def test(run,kit):
 assert kit.testing
 o=run({'text':'소파 구매할게요'},kit)
 assert isinstance(o,dict) and 'state' in o
 if 'data' in o: assert 'checkout_jwt' in o['data']