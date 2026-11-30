def test(run,kit):
 r=run({},kit)
 assert r['ok'] and r['file']=='test_category_patch_sample.txt'
