def test(run,kit):
 assert run({},kit)=={'ok':False,'error':'mode'}
 assert run({'mode':'benchmark'},kit).get('ok') in (True,False)
