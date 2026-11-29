def test(run,kit):
 r=run({},kit)
 assert r['file']=='test_card.json' and sum(r['stock'].values())==r['units']
