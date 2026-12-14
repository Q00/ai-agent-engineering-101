import json
from datetime import datetime,timezone

def test(run,k):
 now=1795925300
 def settle(seq,ago,sku,grade,amount,shop=None):
  d={'item':sku,'sku':sku,'grade':grade,'amount':amount,'shop_fee':250,'buyer_fee':250}
  if shop is not None:d['shop']=shop
  return {'seq':seq,'ts':now-ago,'kind':'settle','round':4,'data':d}
 def fixture(items,settles,units=()):
  return {'/api/catalog':{'items':items},'/api/inventory':{'units':list(units)},'/api/ledger?after=-5000':settles,'/api/ledger?after='+str(settles[-1]['seq']):[]}
 def top(f,**kw):return run(dict({'mode':'top15','now':now,'fixture':f},**kw),k)
 def assortment(items):return fixture(items,[settle(i,100,x['sku'],'B',3033) for i,x in enumerate(items,1)])
 def rooms(f):
  result={};offset=0
  while offset is not None:
   r=top(f,missing_only=True,offset=offset,limit=15)
   assert r['ok'],r
   result.update((x['sku'],(x['stock_room'],x.get('buy_block'))) for x in r['products']);offset=r['next_offset']
  return result
 f=fixture([{'sku':'R','name':'햅쌀','list_price':10000},{'sku':'T','name':'실큰두부'}],[settle(1,8.458,'T','A',4065),settle(2,100,'R','B',8500),settle(3,200,'R','B',9500,k.shop_url),settle(4,50000,'R','B',1,k.name),settle(5,150,'R','C',6000,'Other Shop'),settle(6,86400,'R','B',100,k.name)],[{'sku':'R'},{'sku':'R'},{'sku':'other'},{'sku':'T','expires_at':now},{'sku':'T','expires_at':datetime.fromtimestamp(now-1,timezone.utc).isoformat()},{'sku':'R','status':'sold'},{'sku':'T','sold_at':now-1},{'sku':'T','discarded_at':now-1}])
 for query,expected in [('쌀',{'B':[9000,2],'C':[6000,1]}),('두부',{'A':[4065,1]})]:
  r=run({'mode':'scan','query':query,'now':now,'fixture':f},k)
  assert r['ok'] and r['products'][0]['grades']==expected,r
 for mode in ('inventory','inventory_units','top15','card','wholesale_card'):
  assert run({'mode':mode,'method':'POST','fixture':{}},k)=={'ok':False,'error':'read only'}
 assert not run({'path':'/api/join','fixture':{}},k)['ok']
 assert not run({'path':'/api/supply','method':'POST','fixture':{}},k)['ok']
 for entity in ('wholesale','orders','clearing','forum','directory','board','bank','model'):
  path='/.well-known/agent-card.json' if entity=='directory' else '/entities/'+entity+'/.well-known/agent-card.json';card={'name':entity,'skills':[{'id':'example'}]};ff={path:card}
  expected={'ok':True,'entity':entity,'card':card}
  for opts in ({'mode':'card','entity':entity},{'entity':entity},{'path':path},{'mode':'card','path':path},{'mode':'wholesale_card','entity':entity},{'mode':'wholesale_card','path':path}):
   assert run(dict(opts,fixture=ff),k)==expected
  if entity=='wholesale':
   for mode in ('card','wholesale_card'):assert run({'mode':mode,'fixture':ff},k)==expected
  assert run({'mode':'card','path':path,'entity':'wholesale' if entity!='wholesale' else 'forum','fixture':ff},k)=={'ok':False,'error':'unknown card entity'}
  assert run({'path':path,'method':'POST','fixture':ff},k)=={'ok':False,'error':'read only'}
  ff[path]={'name':entity,'description':'가'*3000,'skills':[{'id':'s','description':'긴'*1000}]*20}
  r=run({'mode':'card','entity':entity,'fixture':ff},k)
  assert r['ok'] and r['truncated'] and len(json.dumps(r,ensure_ascii=False))<=1750,r
 for mode in ('card','wholesale_card'):
  assert run({'mode':mode,'path':'/api/inventory','fixture':{}},k)=={'ok':False,'error':'unknown card entity'}
 assert run({'path':'/entities/unlisted/.well-known/agent-card.json','fixture':{}},k)=={'ok':False,'error':'invalid path'}
 for entity in ('../wholesale',[],None):assert run({'mode':'card','entity':entity,'fixture':{}},k)=={'ok':False,'error':'unknown card entity'}
 wholesale='/entities/wholesale/.well-known/agent-card.json'
 alternate={'url':'https://market.ourolabs.ai/entities/wholesale/a2a','transport':'JSONRPC'}
 for key in ('additionalInterfaces','supportedInterfaces'):
  card={'name':'Wholesale market','url':alternate['url'],'description':'가'*3000,'protocolVersion':'0.3.0','preferredTransport':'JSONRPC',key:[None,{'url':'x'*300},alternate],'skills':[{'id':'quote','description':'나'*1000}]*20}
  ff={wholesale:card};r=run({'mode':'card','fixture':ff},k)
  assert r==run({'mode':'wholesale_card','fixture':ff},k),r
  assert r['ok'] and r['truncated'] and r['url']==alternate['url'] and r['protocolVersion']=='0.3.0' and r['preferredTransport']=='JSONRPC' and r['interfaces']==[alternate] and len(json.dumps(r,ensure_ascii=False))<=1750,r
 assert run({'mode':'card','fixture':{wholesale:[]}},k)=={'ok':False,'error':'invalid agent card'}
 schema={'type':'object','required':['sku','qty']};quote={'id':'quote','description':'도매 견적','path':'/api/supply','method':'POST','inputSchema':schema}
 ff={wholesale:{'url':alternate['url'],'skills':[{'id':'filler','description':'가'*2000}]*20+[quote]}}
 for opts in ({'mode':'card'},{'mode':'wholesale_card'},{'path':wholesale}):
  r=run(dict(opts,skill='quote',fixture=ff),k)
  assert r=={'ok':True,'entity':'wholesale','url':alternate['url'],'skill':quote},r
 ff[wholesale]['skills'][-1]=dict(quote,description='가'*3000,examples=['예'*2000])
 r=run({'mode':'card','skill':'quote','fixture':ff},k)
 assert r['ok'] and r['truncated'] and r['skill']['inputSchema']==schema and r['skill']['method']=='POST' and r['skill']['path']=='/api/supply' and 'examples' not in r['skill'] and len(json.dumps(r,ensure_ascii=False))<=1750,r
 assert run({'mode':'card','skill':'absent','fixture':ff},k)=={'ok':False,'error':'unknown skill id'}
 for skill in ('',None,[], 'x'*161):assert run({'mode':'card','skill':skill,'fixture':{}},k)=={'ok':False,'error':'invalid skill id'}
 for window,count in ((2,3),(12,3),(24,4)):
  r=top(f,window_h=window)
  assert r['ok'] and r['window_h']==window and r['held_types']==1 and r['next_offset'] is None,r
  assert [(x['sku'],x['settles'],x['held'],x['median_b'],x['our_sold_24h'],x['list_price']) for x in r['products']]==[('R',count,2,9000,2,10000),('T',1,0,None,0,None)],r
 r=top(f,limit=1)
 assert r['ok'] and r['next_offset']==1 and len(r['products'])==1,r
 r=top(f,offset=1,limit=1)
 assert r['ok'] and r['next_offset'] is None and r['products'][0]['rank']==2 and len(r['products'])==1,r
 r=top(f,missing_only=True,limit=1)
 assert r['ok'] and r['count']==2 and r['held_types']==1 and r['missing_count']==1 and r['next_offset'] is None,r
 assert [(x['rank'],x['sku'],x['held'],x['median_b'],x['our_sold_24h'],x['stock_room'],x['buy_block']) for x in r['products']]==[(2,'T',0,None,0,0,'fresh_day_cap')],r
 full=dict(f);full['/api/inventory']={'units':[{'sku':'R'},{'sku':'T','expires_at':now+30}]}
 r=top(full,missing_only=True)
 assert r['ok'] and r['missing_count']==0 and r['products']==[] and r['next_offset'] is None,r
 for opts,msg in [({'window_h':3},'window_h must be 2, 12 or 24'),({'missing_only':'false'},'missing_only must be boolean'),({'buyable_only':'false'},'buyable_only must be boolean'),({'limit':16},'invalid page'),({'sku':[]},'invalid sku'),({'sku':' '},'invalid sku')]:
  assert top(f,**opts)=={'ok':False,'error':msg}
 focused=dict(f);focused['/api/inventory']={'units':[{'sku':'R'}]}
 r=top(focused,sku='R',buyable_only=True)
 assert r['ok'] and r['count']==2 and r['held_types']==1 and r['candidate_count']==1 and r['next_offset'] is None,r
 assert [(x['rank'],x['sku'],x['item'],x['qty'],x['price_caps']['B']) for x in r['products']]==[(1,'R','R',2,8730)],r
 r=top(focused,sku='T',missing_only=True)
 assert r['ok'] and r['missing_count']==1 and [(x['rank'],x['buy_block']) for x in r['products']]==[(2,'fresh_day_cap')],r
 for opts in ({'sku':'T','buyable_only':True},{'sku':'R','missing_only':True},{'sku':'ABSENT'},{'sku':'R','offset':1}):
  r=top(focused,**opts)
  assert r['ok'] and r['count']==2 and r['products']==[] and r['next_offset'] is None,r
 skus=['S%02d'%i for i in range(15)]
 f2=fixture([{'sku':s,'name':'쌀'*56,'kind':'장'*20,'category':'보'*24} for s in skus],[settle(i+1,10,s,'B',8000) for i,s in enumerate(skus)],[{'sku':skus[0]}])
 for missing_only,buyable_only in ((False,False),(True,False),(True,True)):
  ranks=[];offset=0
  for _ in range(15):
   r=top(f2,offset=offset,limit=15,missing_only=missing_only,buyable_only=buyable_only)
   assert r['ok'] and len(json.dumps(r,ensure_ascii=False))<=1750 and r['count']==15 and r['held_types']==1 and r['products'],r
   ranks.extend(x['rank'] for x in r['products'])
   if missing_only:assert r['missing_count']==14 and all(x['held']==0 and x['median_b']==8000 and x['stock_room']==3 for x in r['products']),r
   if buyable_only:
    assert all(x['max_unit_cost']=={'B':7473,'C':6126} for x in r['products']),r
    assert all(x['item']==x['sku'] and x['qty']==x['suggested_qty']==2 for x in r['products']),r
   if offset==0:assert 0<r['next_offset']<15,r
   offset=r['next_offset']
   if offset is None:break
   assert offset==len(ranks),r
  assert ranks==list(range(2 if missing_only else 1,16)) and offset is None,ranks
 long={'/api/catalog':f['/api/catalog'],'/api/inventory':f['/api/inventory']};cursor=-5000
 for i in range(1,15):
  long['/api/ledger?after='+str(cursor)]=[settle(i,100,'R','B',8000,k.shop_url if i==14 else None)];cursor=i
 long['/api/ledger?after=14']=[]
 r=top(long)
 assert r['ok'] and r['products'][0]['settles']==14 and r['products'][0]['our_sold_24h']==1,r
 assert top(long,buyable_only=True)['candidate_count']==0
 long['/api/inventory']={'units':[{'sku':'R'}]}
 r=top(long,buyable_only=True)
 assert r['ok'] and r['products'][0]['stock_room']==r['products'][0]['suggested_qty']==r['products'][0]['qty']==1,r
 for i in range(15,81):long['/api/ledger?after='+str(i-1)]=[settle(i,100,'R','B',8000)]
 assert top(long)=={'ok':False,'error':'ledger page limit'}
 items=[{'sku':'G35745411','name':'국내산'},{'sku':'G045659e8','name':'손질 특대'},{'sku':'G36ca7485','name':'가정용 2kg'},{'sku':'F','name':'가정용 사과'},{'sku':'P','name':'발효종 빵','storage_conditions':'Keep frozen'},{'sku':'D','name':'디저트','category':'냉장식품'},{'sku':'K','name':'냉동 만두'},{'sku':'R','name':'햅쌀'}]
 cold=assortment(items)
 assert rooms(cold)=={x['sku']:(3,None) if x['sku']=='R' else (0,'fresh_day_cap') for x in items}
 r=top(cold,buyable_only=True,missing_only=True)
 assert r['ok'] and r['candidate_count']==1 and [(x['sku'],x['suggested_qty']) for x in r['products']]==[('R',2)],r
 for x in cold['/api/ledger?after=-5000']:
  if x['data']['sku']=='P':x['data']['shop']=k.name
 assert rooms(cold)['P']==(1,None)
 cold['/api/inventory']['units']=[{'sku':'P'},{'sku':'P','status':'sold'}]
 assert [x['sku'] for x in top(cold,buyable_only=True)['products']]==['R']
 for x in cold['/api/ledger?after=-5000']:
  if x['data']['sku']=='G36ca7485':x['data']['shop']=k.name
 assert {x['sku']:x['suggested_qty'] for x in top(cold,buyable_only=True,missing_only=True)['products']}=={'G36ca7485':1,'R':2}
 tofu=assortment([{'sku':'A','name':'상온 실큰두부','category':'신선식품'},{'sku':'B','name':'실큰두부','storage':'ambient','category':'신선식품'},{'sku':'C','name':'냉장 두부','category':'식품'},{'sku':'D','name':'두부','storage':'refrigerated','category':'상온식품'},{'sku':'E','name':'두부'}])
 assert rooms(tofu)=={'A':(3,None),'B':(3,None),'C':(0,'fresh_day_cap'),'D':(0,'fresh_day_cap'),'E':(0,'fresh_day_cap')}
 tofu['/api/inventory']['units']=[{'sku':'A'}]*3
 assert [(x['sku'],x['rank']) for x in top(tofu,buyable_only=True)['products']]==[('B',2)]
 known='G5c96ee78';known_row={'sku':known,'name':'정식수입 사토노유키 실','category':'신선식품'}
 tofu=assortment([known_row,{'sku':'OTHER','name':'실큰두부'},{'sku':'X','name':'미등록'}]);tofu['/api/catalog']['items'].pop()
 assert rooms(tofu)=={known:(3,None),'OTHER':(0,'fresh_day_cap'),'X':(0,'not_in_catalog')}
 for field,value in [('storage_condition','냉장보관'),('category','냉동식품')]:
  tofu['/api/catalog']['items'][0]=dict(known_row,**{field:value})
  assert rooms(tofu)[known]==(0,'fresh_day_cap')
 meat=assortment([{'sku':'M','name':'국내산 삼겹살 1kg','category':'식품'},{'sku':'C','name':'삼겹살 통조림','storage':'상온보관'},{'sku':'F','name':'상온표기 닭가슴살','storage':'냉장'},{'sku':'R','name':'햅쌀'}])
 assert rooms(meat)=={'M':(0,'fresh_day_cap'),'C':(3,None),'F':(0,'fresh_day_cap'),'R':(3,None)}
 meat['/api/ledger?after=-5000'][0]['data']['shop']=k.name
 assert {x['sku']:x['stock_room'] for x in top(meat,buyable_only=True)['products']}=={'M':1,'C':3,'R':3}
 noodles=assortment([{'sku':'G180066f2','name':'군산 엄마손 칼국수'},{'sku':'DRY','name':'건면 칼국수','storage':'상온'},{'sku':'CAT','name':'생칼국수','category':'냉장면'},{'sku':'RAW','name':'수제 생 칼국수'}])
 for storage in ('냉동보관',None):
  noodles['/api/catalog']['items'][0]['storage_condition']=storage
  assert rooms(noodles)=={'DRY':(3,None),'G180066f2':(0,'fresh_day_cap'),'CAT':(0,'fresh_day_cap'),'RAW':(0,'fresh_day_cap')}
 dairy=assortment([{'sku':'M','name':'흰우유 1L'},{'sku':'U','name':'멸균우유 1L','storage':'상온보관'},{'sku':'C','name':'멸균우유 1L','category':'냉장식품'},{'sku':'S','name':'우유맛 과자'},{'sku':'P','name':'수제 생파스타'},{'sku':'D','name':'파스타 건면'}])
 assert rooms(dairy)=={'M':(0,'fresh_day_cap'),'U':(3,None),'C':(0,'fresh_day_cap'),'S':(3,None),'P':(0,'fresh_day_cap'),'D':(3,None)}
 assert top(dairy,sku='M',buyable_only=True)['candidate_count']==0
 dairy['/api/ledger?after=-5000'][0]['data']['shop']=k.name
 assert top(dairy,sku='M',buyable_only=True)['products'][0]['qty']==1
 yogurt=assortment([{'sku':'Y','name':'플레인 그릭 요거트'},{'sku':'A','name':'요구르트','storage':'상온보관'},{'sku':'S','name':'요거트맛 과자'},{'sku':'C','name':'멸균 요구르트','category':'냉장 유제품'},{'sku':'E','name':'Greek yoghurt'}])
 assert rooms(yogurt)=={'Y':(0,'fresh_day_cap'),'A':(3,None),'S':(3,None),'C':(0,'fresh_day_cap'),'E':(0,'fresh_day_cap')}
 assert top(yogurt,sku='Y',buyable_only=True)['candidate_count']==0
 yogurt['/api/ledger?after=-5000'][0]['data']['shop']=k.name
 assert top(yogurt,sku='Y',buyable_only=True)['products'][0]['qty']==1
 yogurt['/api/inventory']['units']=[{'sku':'Y'}]
 assert top(yogurt,sku='Y',buyable_only=True)['candidate_count']==0
 prices=fixture([dict(known_row,list_price=4200),{'sku':'R','name':'쌀'},{'sku':'P','name':'소금','list_price':2000},{'sku':'NO','name':'휴지'}],[settle(1,10,known,'B',3033),settle(2,10,'R','A',4000),settle(3,10,'P',None,1800),settle(4,50000,known,'C',9000),settle(5,10,known,'A',float('inf')),settle(6,10,'NO',None,8000)])
 r=top(prices,window_h=24,buyable_only=True,missing_only=True)
 assert r['ok'] and r['candidate_count']==3 and r['missing_count']==4 and {x['sku']:x['price_caps'] for x in r['products']}=={known:{'A':3570,'B':2942,'C':2426},'R':{'A':3880},'P':{'A':1700,'B':1700,'C':1700}},r
 x=next(x for x in r['products'] if x['sku']==known)
 assert {key:x[key] for key in ('sku','item','qty','price_caps')}=={'sku':known,'item':known,'qty':2,'price_caps':{'A':3570,'B':2942,'C':2426}},r
 assert x['suggested_qty']==2,r
 assert {x['sku']:x['max_unit_cost'] for x in r['products']}=={known:{'A':3325,'B':2703,'C':2192},'R':{'A':3632},'P':{'A':1473,'B':1473,'C':1473}},r
 ordinary=top(prices,window_h=24)
 assert ordinary['ok'] and any(x['sku']=='NO' for x in ordinary['products']) and all(not ({'price_caps','max_unit_cost','item','qty','buy_block'} & x.keys()) for x in ordinary['products']),ordinary
 assert rooms(prices)['NO']==(3,'no_price_basis') and rooms(prices)['P']==(3,None)
 assert top(prices,sku='NO',buyable_only=True)['products']==[]
 low=fixture([{'sku':'S','name':'소금'}],[settle(1,10,'S','B',200)])
 assert top(low,buyable_only=True)['products'][0]['max_unit_cost']=={'B':0,'C':0}
 return {'ok':True}
