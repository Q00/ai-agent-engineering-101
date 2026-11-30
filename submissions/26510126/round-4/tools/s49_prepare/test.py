def test(run,kit):
 r=run({},kit)
 assert r['ok'] and r['file']=='test_s49_sample.txt'
