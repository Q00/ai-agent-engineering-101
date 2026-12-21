def test(run,kit):
 import time
 r=run({'op':'card','_inventory':{'units':[{'unit':'unique-test-unit-987','name':'쌀','grade':'B','cost':10000,'sku':'test-sku-987','expires_at':int(time.time())+86400} ]}} ,kit)
 assert r.get('written') is True
 assert any('쌀' in x and 'B등급' in x for x in r.get('available',[]))
 now=int(time.time())
 units=[{'unit':'test-paper-null','sku':'paper-test','name':'휴지','kind':'goods','grade':'C','cost':10000,'expires_at':None,'supplied_at':now-200000}, {'unit':'test-food-null','sku':'food-null','name':'음식','kind':'food','grade':'A','cost':1000,'expires_at':None}, {'unit':'test-food-exp','sku':'food-exp','name':'만료식품','kind':'food','grade':'A','cost':1000,'expires_at':now-1}, {'unit':'test-goods-exp','sku':'goods-exp','name':'만료상품','kind':'goods','grade':'C','cost':1000,'expires_at':now-1}]
 r=run({'op':'card','_inventory':{'units':units}},kit)
 assert len(r['available'])==1 and '휴지' in r['available'][0] and '기한 없음' in r['available'][0]
 r=run({'op':'post','text':'정리 할인','thread':123},kit)
 assert r['payload']['thread']==123