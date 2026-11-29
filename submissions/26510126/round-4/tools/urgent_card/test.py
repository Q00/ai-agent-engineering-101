def test(run,kit):
 r=run({},kit);assert r['file']=='test_urgent_card.json' and r['first_line'].startswith('오늘 마감 할인:')
