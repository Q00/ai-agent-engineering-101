def test(run,kit):
 r=run({},kit);assert r['file']=='test_card.json' and '일부 구매' in r['description']
