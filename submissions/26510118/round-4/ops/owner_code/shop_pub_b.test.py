def test(run,kit):
 assert callable(run.__globals__['make'])
 return run({},kit)['ok'] is False
