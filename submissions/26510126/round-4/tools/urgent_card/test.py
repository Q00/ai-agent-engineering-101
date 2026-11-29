def test(run,kit):
 r=run({},kit);assert not r['changed'] or (r['file']=='test_urgent_card.json' and '250 credits' in r['description'])
