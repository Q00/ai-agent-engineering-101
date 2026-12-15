def test(run,kit):
 units=[{'kind':'goods','sku':'G00327e80','name':'[다우닝] 플라나 베이직 4인 전체 천연가죽 소파','grade':'A'},{'kind':'goods','sku':'G000f6cda','name':'지나송 커튼 특대형','grade':'B'}]
 r=run({'test_units':units,'test_goods':True},kit)
 assert r.get('ok') is True
 t=str(r.get('text',''))
 assert '100,000크레딧' in t
 assert '190,000' not in t
 assert '35,000크레딧' in t
 assert 'G00327e80' not in t
 return True
