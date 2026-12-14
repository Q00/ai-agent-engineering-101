def test(run,kit):
 import httpx,time,json
 from pathlib import Path
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 now=int(time.time());old=httpx.get;oldp=httpx.post
 D={'/api/chain':{'rpc':'https://rpc.fixture.invalid','credit_wei':1000,'market_fee_bps':200,'network_fee_credits':420},'/api/catalog':[{'sku':'s','kind':'goods','list_price':500}],'/api/demand':{},'/api/restock':{'open':True,'opens_at':now-10,'closes_at':now+100},'/api/forum':[],'/api/inventory':{'start':10000,'storage_due_with_next_lot':3,'storage_per_day':.12,'goods_lose_a_grade_every_hours':48,'units':[]}}
 def g(u,**k):return R(D[u.replace('https://fixture.invalid','')])
 def p(u,**k):return R({'result':'0x3e8' if k['json']['method']=='eth_getBalance' else '0x1'})
 try:
  httpx.get=g;httpx.post=p
  z=run({},kit);e=json.loads(Path('state/shop/evidence.json').read_text());raw=json.loads(Path('state/shop/evidence_raw.json').read_text())
  assert e['supply_window']['opens_at']==now-10 and e['next_supply_at']>=now and e['next_supply_at']<now+100
  assert e['rules']['storage_per_day_bps']==1200 and e['rules']['goods_hold_seconds']==172800
  assert e['fees']['seller_fixed']==210 and e['launch']['capital_credits']==10000
  assert e['money']['balance_wei']==1000 and e['money']['pending_outgoing_wei'] is None
  assert e['launch']['acquired_units'] is None and e['forum_due_credits'] is None and len(e['service']['unresolved'])==1
  assert e['observed_at']==raw['observed_at'] and z['catalog']==1 and z['status']=='incomplete'
  D['/api/restock']={'open':False,'opens_at':now+500,'closes_at':now+600};run({},kit);e=json.loads(Path('state/shop/evidence.json').read_text());assert e['next_supply_at']==now+500
 finally:httpx.get=old;httpx.post=oldp