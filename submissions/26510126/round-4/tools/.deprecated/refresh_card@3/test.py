def test(run,kit):
 r=run({},kit)
 assert r['file']=='test_card.json' and r['available']<=r['inventory']
