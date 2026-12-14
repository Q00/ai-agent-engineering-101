def test(run,k):
 now=50000
 f={'/api/catalog':{'items':[{'sku':'R','name':'햅쌀','list_price':10000},{'sku':'M','name':'우유'}]},'/api/ledger?after=-5000':{'entries':[{'seq':1,'ts':now-100,'kind':'settle','data':{'sku':'R','grade':'B','price':8500}},{'seq':2,'ts':now-200,'kind':'settle','data':{'sku':'R','grade':'B','price':9500}},{'seq':3,'ts':now-50000,'kind':'settle','data':{'sku':'R','grade':'B','price':1}}]},'/api/ledger?after=3':{'entries':[]}}
 r=run({'mode':'scan','query':'쌀','now':now,'fixture':f},k)
 assert r['ok'] and r['products'][0]['grades']=={'B':[9000.0,2]},r
 assert not run({'path':'/api/supply','method':'POST','fixture':{}},k)['ok']
 return {'ok':True}