def test(run,kit):
    x=run({},kit); assert 'demand' in x and 'restock' in x
