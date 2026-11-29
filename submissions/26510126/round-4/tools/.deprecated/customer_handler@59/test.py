def test(run,kit):
 import json,os
 json.dump({'stock':[{'sku':'G1','name':'사과','quantity':1,'unit':'u1','cost':100}]},open('test_card.json','w'));json.dump({},open('test_checkout_locks.json','w')); assert run({'text':'사과 구매','claimed_from':'x'},kit).get('data')
