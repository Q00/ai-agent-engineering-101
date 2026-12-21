def test(run,kit):
 r=run({'op':'card','_inventory':{'units':[{'unit':'price-test-high','name':'쌀','grade':'B','cost':10000,'sku':'x','expires_at':1796186910}]}},kit)
 assert r['written'] and '10633크레딧' in r['available'][0] and '2026-12-02 13:48 KST' in r['available'][0]
 r=run({'op':'post','text':'안녕하세요','thread':123},kit)
 assert r['payload']['thread']==123
