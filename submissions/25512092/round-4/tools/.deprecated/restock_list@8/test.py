import time
def test(f,k):
 n=time.time();r=f({'items':[{'sku':'T1','target':1,'est_cost':1000}], 'max_spend':3000,'_inventory':[],'_reserved':{}},k);assert r['ok']