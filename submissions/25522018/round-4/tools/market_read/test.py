def test(run,kit):
 assert run({'path':'//evil'},kit).get('error')
 assert run({'path':3},kit).get('error')
