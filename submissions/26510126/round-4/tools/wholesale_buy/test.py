def test(run,kit):
 x=run({},kit)
 assert 'restock' in x and 'prices' in x
