def test(run,kit):
 r=run({},kit)
 assert 'mine' in r and 'recent_sales' in r
