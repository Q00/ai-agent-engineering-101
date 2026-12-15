def test(run, kit):
 units=[
  {'sku':'G000f6cda','name':'지나송 마리엔 웨딩스타일 이중암막커튼 특대형(540×230cm)','kind':'goods','grade':'A','expires_at':None,'cost':97200,'list_price':136900},
  {'sku':'G000f6cda','name':'지나송 마리엔 웨딩스타일 이중암막커튼 특대형(540×230cm)','kind':'goods','grade':'B','expires_at':None,'cost':78873,'list_price':136900},
  {'sku':'G000f6cda','name':'지나송 마리엔 웨딩스타일 이중암막커튼 특대형(540×230cm)','kind':'goods','grade':'A','expires_at':None,'cost':85012,'list_price':136900},
  {'sku':'G00327e80','name':'[다우닝] 플라나 베이직 4인 전체 천연가죽 소파','kind':'goods','grade':'A','expires_at':None,'cost':1358364,'list_price':2246800},
 ]
 r=run({'test_units':units,'test_goods':True},kit)
 t=r.get('text','')
 assert r.get('ok') is True
 assert 'A/B' in t and '커튼' in t and '소파' in t
 assert '190,000' in t and '35,000' in t
 assert len(t)<=400
 return True
