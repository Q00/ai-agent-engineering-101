def test(run,kit):
 x=run({},kit)
 assert '계란' in x['description']
