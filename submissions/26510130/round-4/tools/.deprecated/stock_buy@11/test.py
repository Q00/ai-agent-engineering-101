def test(run,kit):
 r=run({},kit)
 assert r['error']=='SKU 필요'
 r=run({'skus':[]},kit)
 assert r['error']=='SKU 필요'
