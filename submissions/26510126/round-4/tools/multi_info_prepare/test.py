def test(run,kit):
 r=run({},kit)
 assert r['ok'] and r['file']=='test_multi_info_sample.txt'
