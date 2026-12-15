def test(run,kit):
 r=run({'text':'없는상품'},kit); assert 'reply' in r
 r=run({'text':'결제'},kit); assert 'reply' in r
 if 'data' in r: assert r['data']['checkout_jwt']