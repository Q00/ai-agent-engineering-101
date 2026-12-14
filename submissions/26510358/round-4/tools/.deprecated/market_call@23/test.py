import json

def test(run,k):
 now=1795925300
 def settle(seq,ago,sku,grade,amount):
  return {'seq':seq,'ts':now-ago,'kind':'settle','round':4,'data':{'item':sku,'sku':sku,'grade':grade,'amount':amount,'shop_fee':250,'buyer_fee':250}}
 f={'/api/catalog':{'items':[{'sku':'R','name':'햅쌀'},{'sku':'G5c96ee78','name':'실큰두부'}]},'/api/ledger?after=-5000':[settle(33415,8.458,'G5c96ee78','A',4065),settle(33416,100,'R','B',8500),settle(33417,200,'R','B',9500),settle(33418,50000,'R','B',1),settle(33419,150,'R','C',6000)],'/api/ledger?after=33419':[]}
 for query,expected in [('쌀',{'B':[9000,2],'C':[6000,1]}),('두부',{'A':[4065,1]})]:
  r=run({'mode':'scan','query':query,'now':now,'fixture':f},k)
  assert r['ok'] and r['products'][0]['grades']==expected,r
 assert not run({'path':'/api/supply','method':'POST','fixture':{}},k)['ok']
 for entity in ('wholesale','orders','clearing','forum'):
  path='/entities/'+entity+'/.well-known/agent-card.json';card={'name':entity,'skills':[{'id':'example'}]}
  ff={path:card}
  assert run({'mode':'card','entity':entity,'fixture':ff},k)=={'ok':True,'entity':entity,'card':card}
  assert run({'entity':entity,'fixture':ff},k)['card']==card
  ff[path]={'name':entity,'description':'가'*3000,'skills':[{'id':'s','description':'긴'*1000}]*20}
  r=run({'mode':'card','entity':entity,'fixture':ff},k)
  assert r['ok'] and r['truncated'] and len(json.dumps(r,ensure_ascii=False))<=1750,r
 assert run({'mode':'card','entity':'../wholesale','fixture':{}},k)=={'ok':False,'error':'unknown card entity'}
 assert run({'mode':'card','entity':'wholesale','method':'POST','fixture':{}},k)=={'ok':False,'error':'read only'}
 return {'ok':True}
