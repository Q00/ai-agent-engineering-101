def test(run,kit):
 import time
 s=int(time.time()); r=run({'dry_run':True,'mock':{'window':{'opens_at':s,'closes_at':s+100},'balance':99999999,'credit_wei':1,'quote':{'quote':'q','pay':{'wei':'100','to':'0x0'},'goods':100}},'items':[{'sku':'x','qty':1}],'stock_cost':{}},kit); assert r['bought'][0]['action']=='bought'