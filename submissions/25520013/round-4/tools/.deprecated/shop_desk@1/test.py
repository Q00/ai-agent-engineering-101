def test(run,kit):
 fx={'stock':[{'unit':'u1','sku':'S','name':'쌀 5kg','grade':'A'}],'prices':{'u1':{'price':1000,'cost':500}},'inventory':{'units':[{'unit':'u1'}]},'reserved':{}}
 r=run({'dry':True,'text':'쌀 있어요?','claimed_from':'x','fixture':fx},kit)
 assert '쌀' in r['reply'] and 'checkout_jwt' in r['data'] and r['demand']['order_signed']
 r=run({'dry':True,'text':'결제했는데 성사되지 않았어요','claimed_from':'x','fixture':fx},kit)
 assert '확인했습니다' in r['reply']