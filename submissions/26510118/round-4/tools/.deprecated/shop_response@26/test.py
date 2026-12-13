def test(run,kit):
 assert callable(run)
 assert callable(run.__globals__['_core'])
 assert callable(run.__globals__['decide'])
 assert callable(run.__globals__['understand'])
 assert run.__globals__['TRIAL_PCT']==90
 assert 'G4e4eabdb' in run.__globals__['MAIN']
 return True
