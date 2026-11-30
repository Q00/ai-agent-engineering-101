def test(run,kit):
 r=run({},kit)
 assert r['ok'] and r['path']=='test_conditional_logic.py'
