def test(run,kit):
 r=run({},kit)
 assert r['ok'] and r['total_units']==3 and r['skus']==2
 assert '코나 커피 200g(G1): B 2개 6500~6800원(12~24h)' in r['summary']
 assert len(r['summary'])<=1500
