def test(run,kit):
 r=run({},kit)
 assert r['ok'] and '첫 구매 5%' in r['card']['description']
