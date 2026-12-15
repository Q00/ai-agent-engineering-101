import time
def test(run,kit):
 s=int(time.time());r=run({'dry_run':True,'mock':{'window':{'opens_at':s,'closes_at':s+1000},'balance':99999999,'credit_wei':1,'quote':{'quote':'q','pay':{'wei':'100','to':'0x0'},'goods':100}},'items':[{'sku':'__forge_test_unique__','qty':1}]},kit);assert r['bought'] and r['bought'][0]['action']=='bought'