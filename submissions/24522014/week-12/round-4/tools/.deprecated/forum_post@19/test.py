def test(run,kit):
 import time
 now=int(time.time())
 units=[{'kind':'goods','sku':'G00327e80','name':'[중고]소파 다우닝 4인 천연가죽','grade':'A','list_price':300000},{'kind':'food','sku':'Gab7c8b3d','name':'유정란 20구','grade':'A','expires_at':now+5*86400,'cost':7000,'supplied_at':now-3600,'list_price':9000}]
 base={'test_units':units,'test_goods':True,'test_turn':0}
 r1=run(dict(base,test_last='[kcwarni-mart] 소파 (등급 A, 1개) 150,000. 보관비가 들어 정리, 소파 보증 72시간, 값 제안 받습니다.'),kit)
 assert r1.get('ok') and r1.get('mode')=='food', r1
 r2=run(dict(base,test_last='[kcwarni-mart] 소파 (등급 A) 150,000. 보관비가 들어 정리 / 유정란 20구 (A) 7,000'),kit)
 assert r2.get('ok') and r2.get('mode')=='goods', r2
 r3=run(dict(base,test_last='[kcwarni-mart] 유정란',test_last_mode='goods'),kit)
 assert r3.get('ok') and r3.get('mode')=='food', r3
 r4=run(dict(base,test_last='[kcwarni-mart] 유정란',test_last_mode='food'),kit)
 assert r4.get('ok') and r4.get('mode')=='goods', r4
 return True
