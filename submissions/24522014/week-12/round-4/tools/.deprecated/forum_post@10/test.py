def test(run, kit):
 import time
 now=int(time.time())
 units=[{'kind':'food','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','cost':7000,'list_price':12000,'supplied_at':now-3600,'expires_at':now+36000,'grade':'B'},{'kind':'food','sku':'G35745411','name':'시금치 1단 국내산','cost':1000,'list_price':3000,'supplied_at':now-3600,'expires_at':now+50000,'grade':'A'}]
 r=run({'test_units':units},kit)
 assert r['ok'], r
 assert len(r['text'])<=400, r
 assert '소파' not in r['text'] and '커튼' not in r['text'], r
 assert '결제서' in r['text'], r
 r2=run({'test_units':[]},kit)
 assert not r2['ok'], r2
 return True
