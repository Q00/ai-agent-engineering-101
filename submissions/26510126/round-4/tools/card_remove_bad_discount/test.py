def test(run,kit):
 r=run({},kit); assert '오늘 마감 할인:' not in r['description']
