def test(run,kit):
 r=run({'text':'토퍼 있나요?'},kit)
 assert 'A급 3개' in r['reply']
 assert 'C급' in r['reply']
 r=run({'text':'A급 구매','data':{'item':'G006cebbb','price':29000,'task':'t1'}},kit)
 assert r['state']=='completed'
 assert 'receipt' in r['data']