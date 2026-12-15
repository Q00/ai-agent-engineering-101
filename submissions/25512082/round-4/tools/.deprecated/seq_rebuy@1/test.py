def test(run,kit):
 c={'market_fee_bps':100,'network_fee_credits':420,'market_address':'0xabc','credit_wei':1000}; n=100000
 q={'units':[{'unit':'u','sku':'Gbdf2bd7b','grade':'B','expires_at':n+26000}],'quote':'q','expires_at':n+120,'total':1900,'pay':{'to':'0xabc','wei':1900000}}
 def v(x,sku='Gbdf2bd7b'): return run({'_test':'validate','q':x,'sku':sku,'chain':c,'now':n},kit)['valid']
 assert v(q)
 import copy
 for field,value in [('grade','C'),('expires_at',n+20),('sku','other')]:
  z=copy.deepcopy(q);z['units'][0][field]=value;assert not v(z)
 z=copy.deepcopy(q);z['total']=2058;assert not v(z)
 z=copy.deepcopy(q);z['expires_at']=n-1;assert not v(z)
 z=copy.deepcopy(q);z['pay']['wei']=1;assert not v(z)
 assert run({'_test':'commit','approved':True,'valid':True},kit)['calls']==['pay']
 assert not run({'_test':'commit','approved':False,'valid':True},kit)['calls']
 assert not run({'_test':'commit','approved':True,'valid':True,'pending':True},kit)['calls']
