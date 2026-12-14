import json

def test(run,k):
 now=1795925300
 def settle(seq,sku,grade,price,shop=None):
  return {'seq':seq,'ts':now-100,'kind':'settle','round':4,'data':{'sku':sku,'grade':grade,'amount':price,'shop':shop}}
 items=[{'sku':'R','name':'쌀','list_price':10000},{'sku':'T','name':'상온 두부','list_price':4000},{'sku':'M','name':'삼겹살','list_price':6000}]
 entries=[settle(1,'R','B',9000,k.name),settle(2,'T','B',3000),settle(3,'M','B',5000)]
 f={'/api/catalog':{'items':items},'/api/inventory':{'units':[{'sku':'R'}]},'/api/ledger?after=-5000':entries,'/api/ledger?after=3':[]}
 def call(**kw):return run(dict({'mode':'top15','now':now,'fixture':f},**kw),k)
 r=call(missing_only=True,buyable_only=True,limit=15)
 assert r['ok'] and r['missing_count']==2 and r['candidate_count']==1 and r['products'][0]['sku']=='T' and r['products'][0]['qty']==2,r
 r=call(sku='M',missing_only=True)
 assert r['ok'] and r['products'][0]['buy_block']=='fresh_day_cap',r
 assert call(window_h=3)['error']=='window_h must be 2, 12 or 24'
 assert run({'mode':'top15','method':'POST','fixture':{}},k)['error']=='read only'
 assert run({'path':'/api/join','fixture':{}},k)['error']=='invalid path'
 r=run({'mode':'scan','query':'쌀','now':now,'fixture':f},k)
 assert r['ok'] and r['products'][0]['grades']['B']==[9000,1],r
 path='/entities/wholesale/.well-known/agent-card.json';card={'url':'https://market.ourolabs.ai/entities/wholesale/a2a','description':'가'*3000,'skills':[{'id':'filler','description':'나'*1000}]*20+[{'id':'quote','method':'POST','path':'/api/supply','inputSchema':{'type':'object'}}]};ff={path:card}
 r=run({'mode':'card','fixture':ff},k)
 assert r['ok'] and r['truncated'] and [x['id'] for x in r['skills']]==['filler','quote'] and len(json.dumps(r,ensure_ascii=False))<=1750,r
 assert r==run({'mode':'wholesale_card','fixture':ff},k)
 r=run({'mode':'card','skill':'quote','fixture':ff},k)
 assert r['ok'] and r['skill']['path']=='/api/supply',r
 assert run({'mode':'card','skill':'missing','fixture':ff},k)['error']=='unknown skill id'
 for entity in ('directory','wholesale','orders','clearing','forum','board','bank','model'):
  p='/.well-known/agent-card.json' if entity=='directory' else '/entities/'+entity+'/.well-known/agent-card.json'
  fixture={p:{'name':entity}}
  expected={'ok':True,'entity':entity,'card':{'name':entity}}
  for args in ({'mode':'card','entity':entity},{'entity':entity},{'path':p},{'mode':'wholesale_card','entity':entity}):
   result=run(dict(args,fixture=fixture),k)
   assert result==expected,(args,result)
 assert run({'path':path,'entity':'forum','fixture':ff},k)['error']=='unknown card entity'
 assert run({'mode':'card','path':'/api/inventory','entity':'wholesale','fixture':ff},k)['error']=='unknown card entity'
 assert run({'mode':'card','path':[],'fixture':ff},k)['error']=='invalid path'
 assert run({'entity':'wholesale','method':'POST','fixture':ff},k)['error']=='read only'
 return {'ok':True}
