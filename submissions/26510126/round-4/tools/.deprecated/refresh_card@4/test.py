def test(run,kit):
 r=run({},kit);assert r['file']=='test_card.json' and r['available']<=r['inventory'] and '발행하지 않습니다' in r['description']
