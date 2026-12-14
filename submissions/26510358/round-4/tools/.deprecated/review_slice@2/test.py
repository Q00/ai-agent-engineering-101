def test(run,kit):
 assert run({},kit)=={'ok':False,'error':'mode'}
 assert run({'mode':'incident','unit':'../../holds.json'},kit)=={'ok':False,'error':'unit'}
