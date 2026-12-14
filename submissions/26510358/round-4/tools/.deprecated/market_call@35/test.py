import json
from datetime import datetime,timezone

def test(run,k):
 now=1795925300
 def settle(seq,ago,sku,grade,amount,shop=None):
  d={'item':sku,'sku':sku,'grade':grade,'amount':amount,'shop_fee':250,'buyer_fee':250}
  if shop is not None:d['shop']=shop
  return {'seq':seq,'ts':now-ago,'kind':'settle','round':4,'data':d}
 f={'/api/catalog':{'items':[{'sku':'R','name':'햅쌀','list_price':10000},{'sku':'T','name':'실큰두부'}]},'/api/ledger?after=-5000':[settle(33415,8.458,'T','A',4065),settle(33416,100,'R','B',8500),settle(33417,200,'R','B',9500,k.shop_url),settle(33418,50000,'R','B',1,k.name),settle(33419,150,'R','C',6000,'Other Shop'),settle(33420,86400,'R','B',100,k.name)],'/api/ledger?after=33420':[]}
 for query,expected in [('쌀',{'B':[9000,2],'C':[6000,1]}),('두부',{'A':[4065,1]})]:
  r=run({'mode':'scan','query':query,'now':now,'fixture':f},k)
  assert r['ok'] and r['products'][0]['grades']==expected,r
 assert not run({'path':'/api/supply','method':'POST','fixture':{}},k)['ok']
 for mode in ('inventory','inventory_units'):
  assert run({'mode':mode,'method':'POST','fixture':{}},k)=={'ok':False,'error':'read only'}
 for entity in ('wholesale','orders','clearing','forum','directory','board','bank','model'):
  path='/.well-known/agent-card.json' if entity=='directory' else '/entities/'+entity+'/.well-known/agent-card.json';card={'name':entity,'skills':[{'id':'example'}]};ff={path:card}
  expected={'ok':True,'entity':entity,'card':card}
  assert run({'mode':'card','entity':entity,'fixture':ff},k)==expected
  assert run({'entity':entity,'fixture':ff},k)['card']==card
  assert run({'path':path,'fixture':ff},k)==expected
  assert run({'mode':'card','path':path,'fixture':ff},k)==expected
  assert run({'mode':'card','path':path,'entity':'wholesale' if entity!='wholesale' else 'forum','fixture':ff},k)=={'ok':False,'error':'unknown card entity'}
  assert run({'path':path,'method':'POST','fixture':ff},k)=={'ok':False,'error':'read only'}
  ff[path]={'name':entity,'description':'가'*3000,'skills':[{'id':'s','description':'긴'*1000}]*20}
  r=run({'mode':'card','entity':entity,'fixture':ff},k)
  assert r['ok'] and r['truncated'] and len(json.dumps(r,ensure_ascii=False))<=1750,r
 assert run({'path':'/entities/unlisted/.well-known/agent-card.json','fixture':{}},k)=={'ok':False,'error':'invalid path'}
 assert run({'mode':'card','entity':'../wholesale','fixture':{}},k)=={'ok':False,'error':'unknown card entity'}
 assert run({'mode':'card','entity':'wholesale','method':'POST','fixture':{}},k)=={'ok':False,'error':'read only'}
 f['/api/inventory']={'units':[{'sku':'R'},{'sku':'R'},{'sku':'other'},{'sku':'T','expires_at':now},{'sku':'T','expires_at':datetime.fromtimestamp(now-1,timezone.utc).isoformat()},{'sku':'R','status':'sold'},{'sku':'T','sold_at':now-1},{'sku':'T','discarded_at':now-1}]}
 args={'mode':'top15','now':now,'fixture':f}
 r=run(args,k)
 assert r['ok'] and r['held_types']==1 and r['next_offset'] is None and [(x['sku'],x['settles'],x['held'],x['median_b'],x['our_sold_24h']) for x in r['products']]==[('R',3,2,9000,2),('T',1,0,None,0)],r
 assert [x['list_price'] for x in r['products']]==[10000,None],r
 r=run(dict(args,window_h=24),k)
 assert r['ok'] and r['window_h']==24 and [(x['settles'],x['median_b'],x['our_sold_24h']) for x in r['products']]==[(4,9000,2),(1,None,0)],r
 r=run(dict(args,window_h=2),k)
 assert r['ok'] and r['window_h']==2 and r['products'][0]['settles']==3 and r['products'][0]['our_sold_24h']==2,r
 assert run(dict(args,window_h=3),k)=={'ok':False,'error':'window_h must be 2, 12 or 24'}
 r=run(dict(args,offset=0,limit=1),k)
 assert r['ok'] and r['next_offset']==1 and len(r['products'])==1,r
 r=run(dict(args,offset=1,limit=1),k)
 assert r['ok'] and r['next_offset'] is None and r['products'][0]['rank']==2 and len(r['products'])==1,r
 r=run(dict(args,missing_only=True,limit=1),k)
 assert r['ok'] and r['count']==2 and r['held_types']==1 and r['missing_count']==1 and r['next_offset'] is None,r
 assert [(x['rank'],x['sku'],x['held'],x['median_b'],x['our_sold_24h'],x['stock_room'],x['buy_block']) for x in r['products']]==[(2,'T',0,None,0,0,'fresh_day_cap')],r
 full=dict(f);full['/api/inventory']={'units':[{'sku':'R'},{'sku':'T','expires_at':now+30}]}
 r=run(dict(args,missing_only=True,fixture=full),k)
 assert r['ok'] and r['missing_count']==0 and r['products']==[] and r['next_offset'] is None,r
 assert run(dict(args,missing_only='false'),k)=={'ok':False,'error':'missing_only must be boolean'}
 assert run(dict(args,buyable_only='false'),k)=={'ok':False,'error':'buyable_only must be boolean'}
 assert run(dict(args,limit=16),k)=={'ok':False,'error':'invalid page'}
 assert not run(dict(args,method='POST'),k)['ok']
 skus=['S%02d'%i for i in range(15)]
 f2={'/api/catalog':{'items':[{'sku':s,'name':'쌀'*56,'kind':'장'*20,'category':'보'*24} for s in skus]},'/api/inventory':{'units':[{'sku':skus[0]}]},'/api/ledger?after=-5000':[settle(i+1,10,s,'B',8000) for i,s in enumerate(skus)],'/api/ledger?after=15':[]}
 for missing_only in (False,True):
  ranks=[];offset=0
  for _ in range(15):
   r=run(dict(args,offset=offset,limit=15,missing_only=missing_only,fixture=f2),k)
   assert r['ok'] and len(json.dumps(r,ensure_ascii=False))<=1750 and r['count']==15 and r['held_types']==1 and r['products'],r
   ranks.extend(x['rank'] for x in r['products'])
   if missing_only:assert r['missing_count']==14 and all(x['held']==0 and x['median_b']==8000 and x['stock_room']==3 for x in r['products']),r
   if offset==0:assert 0<r['next_offset']<15,r
   offset=r['next_offset']
   if offset is None:break
   assert offset==len(ranks),r
  assert ranks==list(range(2 if missing_only else 1,16)) and offset is None,ranks
 long={'/api/catalog':f['/api/catalog'],'/api/inventory':f['/api/inventory']}
 cursor=-5000
 for i in range(1,15):
  long['/api/ledger?after='+str(cursor)]=[settle(i,100,'R','B',8000,k.shop_url if i==14 else None)];cursor=i
 long['/api/ledger?after=14']=[]
 r=run(dict(args,fixture=long),k)
 assert r['ok'] and r['products'][0]['settles']==14 and r['products'][0]['our_sold_24h']==1,r
 r=run(dict(args,fixture=long,buyable_only=True),k)
 assert r['ok'] and r['products']==[] and r['candidate_count']==0,r
 long['/api/inventory']={'units':[{'sku':'R'}]}
 r=run(dict(args,fixture=long,buyable_only=True),k)
 assert r['ok'] and r['products'][0]['stock_room']==r['products'][0]['suggested_qty']==1,r
 for i in range(15,81):long['/api/ledger?after='+str(i-1)]=[settle(i,100,'R','B',8000)]
 assert run(dict(args,fixture=long),k)=={'ok':False,'error':'ledger page limit'}
 fresh={'/api/catalog':{'items':[{'sku':'G35745411','name':'국내산 시금치 1kg'},{'sku':'G045659e8','name':'손질 가자미 특대'},{'sku':'G36ca7485','name':'제철과일 사과 가정용'},{'sku':'R','name':'햅쌀'}]},'/api/inventory':{'units':[{'sku':'G045659e8'},{'sku':'G045659e8','status':'sold'}]},'/api/ledger?after=-5000':[settle(1,100,'G35745411','B',6266,'Other Shop'),settle(2,100,'G045659e8','B',9180,k.shop_url),settle(3,50000,'G045659e8','B',9180,k.name),settle(4,100,'G36ca7485','B',5297,'Other Shop'),settle(5,100,'R','B',9000)],'/api/ledger?after=5':[]}
 r=run(dict(args,fixture=fresh),k)
 assert r['ok'],r
 by={x['sku']:x for x in r['products']}
 assert {s:by[s]['fresh_cap'] for s in ('G35745411','G045659e8','G36ca7485')}=={'G35745411':0,'G045659e8':1,'G36ca7485':0},r
 assert 'fresh_cap' not in by['R'],r
 r=run(dict(args,fixture=fresh,buyable_only=True,limit=1),k)
 assert r['ok'] and r['candidate_count']==2 and r['next_offset']==1 and r['products'][0]['sku']=='G045659e8' and r['products'][0]['stock_room']==1 and r['products'][0]['suggested_qty']==1,r
 r=run(dict(args,fixture=fresh,missing_only=True,buyable_only=True),k)
 assert r['ok'] and r['missing_count']==3 and r['candidate_count']==1 and r['next_offset'] is None and r['products'][0]['sku']=='R' and r['products'][0]['stock_room']==3 and r['products'][0]['suggested_qty']==2,r
 tofu={'/api/catalog':{'items':[{'sku':'A','name':'상온 실큰두부','category':'신선식품'},{'sku':'B','name':'실큰두부','storage':'ambient','category':'신선식품'},{'sku':'C','name':'냉장 두부','category':'식품'},{'sku':'D','name':'두부','storage':'refrigerated','category':'상온식품'},{'sku':'E','name':'두부'}]},'/api/inventory':{'units':[]},'/api/ledger?after=-5000':[settle(i,100,s,'B',3000) for i,s in enumerate('ABCDEX',1)],'/api/ledger?after=6':[]}
 r=run(dict(args,fixture=tofu),k)
 assert r['ok'] and {x['sku']:x.get('fresh_cap') for x in r['products']}=={'A':None,'B':None,'C':0,'D':0,'E':0},r
 r=run(dict(args,fixture=tofu,missing_only=True,limit=15),k)
 by={x['sku']:x for x in r['products']}
 assert r['ok'] and by['X']['buy_block']=='not_in_catalog' and by['X']['stock_room']==0 and by['C']['buy_block']=='fresh_day_cap' and 'buy_block' not in by['A'],r
 r=run(dict(args,fixture=tofu,buyable_only=True),k)
 assert r['ok'] and r['candidate_count']==2 and [(x['sku'],x['stock_room']) for x in r['products']]==[('A',3),('B',3)],r
 tofu['/api/inventory']['units']=[{'sku':'A'}]*3
 r=run(dict(args,fixture=tofu,buyable_only=True),k)
 assert r['ok'] and [(x['sku'],x['rank']) for x in r['products']]==[('B',2)],r
 known='G5c96ee78';known_row={'sku':known,'name':'정식수입 사토노유키 실','category':'신선식품'}
 known_f={'/api/catalog':{'items':[known_row,{'sku':'OTHER','name':'실큰두부'}]},'/api/inventory':{'units':[]},'/api/ledger?after=-5000':[settle(1,100,known,'B',3033),settle(2,120,'OTHER','B',3100)],'/api/ledger?after=2':[]}
 r=run(dict(args,fixture=known_f,missing_only=True,buyable_only=True),k)
 assert r['ok'] and [(x['sku'],x['median_b'],x['suggested_qty']) for x in r['products']]==[(known,3033,2)],r
 for field,value in [('storage_condition','냉장보관'),('category','냉동식품')]:
  known_f['/api/catalog']['items'][0]=dict(known_row,**{field:value})
  r=run(dict(args,fixture=known_f,missing_only=True),k)
  assert r['ok'] and all(x['buy_block']=='fresh_day_cap' and x['stock_room']==0 for x in r['products']),r
 meat={'/api/catalog':{'items':[{'sku':'M','name':'국내산 삼겹살 1kg','category':'식품'},{'sku':'C','name':'삼겹살 통조림','storage':'상온보관'},{'sku':'F','name':'상온표기 닭가슴살','storage':'냉장'},{'sku':'R','name':'햅쌀'}]},'/api/inventory':{'units':[]},'/api/ledger?after=-5000':[settle(i,100,s,'B',8000) for i,s in enumerate('MCFR',1)],'/api/ledger?after=4':[]}
 r=run(dict(args,fixture=meat),k)
 assert r['ok'] and {x['sku']:x.get('fresh_cap') for x in r['products']}=={'M':0,'C':None,'F':0,'R':None},r
 r=run(dict(args,fixture=meat,buyable_only=True),k)
 assert r['ok'] and [x['sku'] for x in r['products']]==['C','R'],r
 meat['/api/ledger?after=-5000'][0]['data']['shop']=k.name
 r=run(dict(args,fixture=meat,buyable_only=True),k)
 assert r['ok'] and {x['sku']:x['stock_room'] for x in r['products']}=={'M':1,'C':3,'R':3},r
 noodles={'/api/catalog':{'items':[{'sku':'G180066f2','name':'군산 엄마손 칼국수','storage_condition':'냉동보관'},{'sku':'DRY','name':'건면 칼국수','storage':'상온'},{'sku':'CAT','name':'생칼국수','category':'냉장면'}]},'/api/inventory':{'units':[]},'/api/ledger?after=-5000':[settle(1,100,'G180066f2','B',6200),settle(2,100,'DRY','B',4500),settle(3,100,'CAT','B',4300)],'/api/ledger?after=3':[]}
 for storage in ('냉동보관',None):
  noodles['/api/catalog']['items'][0]['storage_condition']=storage
  r=run(dict(args,fixture=noodles,missing_only=True),k)
  assert r['ok'] and {x['sku']:(x['stock_room'],x.get('buy_block')) for x in r['products']}=={'DRY':(3,None),'G180066f2':(0,'fresh_day_cap'),'CAT':(0,'fresh_day_cap')},r
 return {'ok':True}
