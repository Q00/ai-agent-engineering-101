def test(run,kit):
 import json,time,httpx
 from pathlib import Path
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 now=int(time.time()); data={'/api/chain':{'rpc':'https://rpc.fixture.invalid','credit_wei':1000,'market_fee_bps':200,'network_fee_credits':420},'/api/catalog':[{'sku':'s'+str(i),'kind':'goods','list_price':500} for i in range(10000)],'/api/demand':{},'/api/restock':{'open':True,'opens_at':now-10,'closes_at':now+100},'/api/forum':[],'/api/inventory':{'start':10000,'units':[],'storage_due_with_next_lot':3,'storage_per_day':0.12,'goods_lose_a_grade_every_hours':48}}
 oldget,oldpost=httpx.get,httpx.post
 try:
  httpx.get=lambda url,**kw:R(data[url.replace(kit.market,'')])
  httpx.post=lambda url,**kw:R({'result':'0x64' if kw['json']['method']=='eth_getBalance' else '0x2'})
  result=run({},kit);e=json.loads(Path('state/shop/evidence.json').read_text());o=json.loads(Path('state/shop/observed.json').read_text());raw=json.loads(Path('state/shop/evidence_raw.json').read_text())
  assert result['catalog']==10000 and len(o['catalog'])==10000 and e['catalog']=={} and Path('state/shop/evidence.json').stat().st_size<500000
  assert e['money']['balance_wei']==100 and e['money']['gas_reserve_wei']==600000 and e['money']['pending_outgoing_wei'] is None
  assert e['fees']['seller_fixed']==210 and e['storage_due_credits']==3 and e['rules']=={'storage_per_day_bps':1200,'goods_hold_seconds':172800}
  assert e['launch']['capital_credits']==10000 and e['launch']['acquired_units'] is None and e['service']['unresolved'] and e['next_supply_at']>=now
  assert len(raw['raw']['catalog'])==10000
 finally:httpx.get,httpx.post=oldget,oldpost