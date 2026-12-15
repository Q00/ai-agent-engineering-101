import time
def test(run,kit):
 now=int(time.time()); u=[{'sku':'r','name':'생수','kind':'food','cost':1000,'list_price':2000,'grade':'A','expires_at':now+7200},{'sku':'r','name':'생수','kind':'food','cost':1000,'list_price':2000,'grade':'B','expires_at':now+14400}]
 r=run({'test_units':u},kit); assert r['ok']; assert '2개(먼저 나가는 물건: 등급 A' in r['text']; assert '23:07 글의 커튼 시작 가격' in r['text']; assert '물건 이름과 원하는 값을 한 줄로 보내면 바로 답합니다' in r['text']; assert '최저가' not in r['text']
