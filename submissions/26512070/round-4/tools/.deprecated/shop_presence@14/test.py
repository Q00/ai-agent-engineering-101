def test(run,kit):
 import time
 r=run({'op':'card','_inventory':{'units':[{'unit':'unique-test-unit-987','name':'쌀','grade':'B','cost':10000,'sku':'test-sku-987','expires_at':int(time.time())+86400} ]}} ,kit)
 assert r.get('written') is True
 assert any('쌀' in x and 'B등급' in x for x in r.get('available',[]))
 r=run({'op':'post','text':'정리 할인','thread':123},kit)
 assert r['payload']['thread']==123