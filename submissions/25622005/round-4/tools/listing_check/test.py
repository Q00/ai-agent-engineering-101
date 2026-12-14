def test(run,kit):
 r=run({},kit)
 assert 'changed' in r and 'prices' in r