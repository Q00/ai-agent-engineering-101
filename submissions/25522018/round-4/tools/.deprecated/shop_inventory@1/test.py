def test(run, kit):
 result=run({},kit)
 assert 'status' in result and 'body' in result
