import time
def test(run,kit):
 now=int(time.time())
 u=[{'sku':'r','name':'생수','kind':'food','cost':1000,'list_price':2000,'grade':'A','expires_at':now+7200,'supplied_at':now},{'sku':'r','name':'생수','kind':'food','cost':1000,'list_price':2000,'grade':'B','expires_at':now+14400,'supplied_at':now}]
 r=run({'test_units':u},kit); assert r['ok']; assert '2개(먼저 나가는 물건: 등급 A' in r['text']; assert '23:07 글의 커튼 시작 가격' in r['text']; assert '물건 이름과 원하는 값을 한 줄로 보내면 바로 답합니다' in r['text']; assert '최저가' not in r['text']
 u2=[{'sku':'x','name':'쌀','kind':'food','cost':10000,'list_price':20000,'grade':'A','expires_at':now+7200,'supplied_at':now}]
 r2=run({'test_units':u2},kit); assert r2['ok']; assert '13,000크레딧' in r2['text']; assert '11,324' not in r2['text']
 u3=[{'sku':'y','name':'커튼','kind':'goods','cost':1,'list_price':1,'grade':'A','expires_at':now+7200,'supplied_at':now}]
 r3=run({'test_units':u3},kit); assert not r3['ok']
 u4=[{'sku':'x','name':'쌀','kind':'food','cost':10000,'list_price':20000,'grade':'A','expires_at':now+7200,'supplied_at':now},{'sku':'G00327e80','name':'소파','kind':'goods','cost':1,'list_price':1,'grade':'A','expires_at':None,'supplied_at':now}]
 r4=run({'test_units':u4},kit); assert r4['ok']; assert '소파 1개, 등급 A, 280,000크레딧' in r4['text']; assert '쌀' in r4['text']
