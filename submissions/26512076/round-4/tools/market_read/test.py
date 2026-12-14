def test(run,kit):
 assert run({'paths':['/api/chain']},kit)['/api/chain']['status']==200
