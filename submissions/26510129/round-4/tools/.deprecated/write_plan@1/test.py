def test(run,kit):
 r=run({},kit)
 assert len(r['products'])==10
 assert r['products'][0]['max_cost']['A']==16077
