def test(run,kit):
 import json,time,httpx
 class Resp:
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 now=int(time.time())
 data={'/api/chain':{'rpc':'https://rpc.fixture.invalid','credit_wei':1000,'market_fee_bps':200,'network_fee_credits':420},'/api/catalog':[{'sku':'s1','kind':'goods','list_price':500}],'/api/demand':{},'/api/restock':{'open':True,'opens_at':now-10,'closes_at':now+100},'/api/forum':[],'/api/inventory':{'start':10000,'units':[],'storage_due_with_next_lot':3,'storage_per_day':0.12,'goods_lose_a_grade_every_hours':48}}
 oldget,oldpost=httpx.get,httpx.post
 try:
  httpx.get=lambda url,**kw:Resp(data[url.replace(kit.market,'')])
  httpx.post=lambda url,**kw:Resp({'result':'0x64' if kw['json']['method']=='eth_getBalance' else '0x2'})
  r=run({},kit);e=json.load(open('state/shop/evidence.json'));raw=json.load(open('state/shop/evidence_raw.json'))
  assert r['status']=='ok' and e['catalog']['s1']['kind']=='goods' and e['catalog']['s1']['list_price']==500
  assert e['launch']=={'capital_credits':10000,'acquired_units':None,'spent_credits':None}
  assert e['fees']['seller_fixed']==210 and e['rules']['storage_per_day_bps']==1200 and e['rules']['goods_hold_seconds']==172800
  assert e['money']['balance_wei']==100 and e['money']['gas_reserve_wei']==600000 and e['money']['pending_outgoing_wei'] is None
  assert e['forum_due_credits'] is None and e['service']['unresolved'][0]['kind']=='tool_failure'
  assert e['supply_window']['opens_at']==now-10 and e['next_supply_at']>=now and raw['observed_at']==e['observed_at']
 finally:httpx.get,httpx.post=oldget,oldpost