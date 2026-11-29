def test(run,kit):
 r=run({},kit)
 assert not r['changed'] or (r['file']=='test_urgent_card.json' and '결제서는 점검 중' in r['description'] and '500 credits' in r['description'])
