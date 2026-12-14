def test(run,k):
 now=1795925300
 def settle(seq,ago,sku,grade,amount):
  return {'seq':seq,'ts':now-ago,'kind':'settle','round':4,'data':{'item':sku,'sku':sku,'grade':grade,'amount':amount,'shop_fee':250,'buyer_fee':250}}
 f={'/api/catalog':{'items':[{'sku':'R','name':'햅쌀'},{'sku':'G5c96ee78','name':'실큰두부'}]},'/api/ledger?after=-5000':[settle(33415,8.458,'G5c96ee78','A',4065),settle(33416,100,'R','B',8500),settle(33417,200,'R','B',9500),settle(33418,50000,'R','B',1),settle(33419,150,'R','C',6000)],'/api/ledger?after=33419':[]}
 for query,expected in [('쌀',{'B':[9000,2],'C':[6000,1]}),('두부',{'A':[4065,1]})]:
  r=run({'mode':'scan','query':query,'now':now,'fixture':f},k)
  assert r['ok'] and r['products'][0]['grades']==expected,r
 assert not run({'path':'/api/supply','method':'POST','fixture':{}},k)['ok']
 return {'ok':True}
