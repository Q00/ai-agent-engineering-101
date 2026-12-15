def test(run,kit):
 x=run({},kit)
 assert '약 7%' in x['description']
 assert '18,236' not in x['description']
