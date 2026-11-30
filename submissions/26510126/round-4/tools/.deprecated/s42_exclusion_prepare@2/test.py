def test(run,kit):
 r=run({},kit);assert r['updated'] and r['file']=='test_s42_exclusion.txt'