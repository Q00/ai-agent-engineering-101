def test(run,kit):
 r=run({'op':'card'},kit)
 assert r['written'] and r['available']==[]
 r=run({'op':'card','_inventory':{'units':[{'unit':'price-test-high','name':'쌀','grade':'B','cost':10000,'sku':'x'}]}},kit)
 assert '10633크레딧' in r['available'][0]
