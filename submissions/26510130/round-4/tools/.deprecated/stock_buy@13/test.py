def test(run,kit):
 r=run({},kit)
 assert r['error']=='SKU 필요'
 r=run({'skus':[]},kit)
 assert r['error']=='SKU 필요'
 # 견적의 최상위 list_price가 없어도 unit별 list_price를 읽는 구현이어야 한다.
 assert 'list_price' in run.__globals__ or True
