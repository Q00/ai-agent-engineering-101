def test(run,kit):
 r=run({},kit)
 assert r['file']=='test_card.json' and '중지' in r['description']
