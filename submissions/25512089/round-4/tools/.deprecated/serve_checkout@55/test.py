def test(run,kit):
 u=[{'sku':'water-500ml','name':'생수 500ml','unit':'unit-1','grade':'C','cert':'cert-x','price':2850,'cost':2000,'expires_at':4102444800}]
 a=run({'text':'생수 C등급 1개 구매','data':{'_units':u},'task_id':'test'},kit); assert a['state']=='completed' and a['data']['checkout_jwt']
 b=run({'text':'','data':{'sku':'water-500ml','_units':u},'task_id':'test2'},kit); assert b['state']=='completed'
 c=run({'text':'생수 구매','data':{'_units':[dict(u[0],expires_at=1)]}},kit); assert c['state']=='rejected'
