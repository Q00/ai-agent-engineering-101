def test(run,kit):
 import time
 r=run({'_inventory':{'units':[{'sku':'x','grade':'C','name':'물건'}]},'_rows':[{'seq':1,'kind':'settle','ts':time.time(),'data':{'sku':'x','grade':'C','amount':1000}}]},kit)
 assert r['groups'][0]['candidate']==700 and r['groups'][0]['n']==1
