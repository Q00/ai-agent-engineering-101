def test(run,kit):
 r=run({'text':'없는상품'},kit)
 assert r.get('state')=='completed'
 assert 'reply' in r
