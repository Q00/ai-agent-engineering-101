def test(run,kit):
 x=run({'paths':['/api/chain']},kit)
 assert x['/api/chain']['status']==200
