def test(run,kit):
 import httpx,time,json
 from pathlib import Path
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 oldg,oldp=httpx.get,httpx.post
 data={'/api/chain':{'rpc':'https://rpc.fixture.invalid','credit_wei':1000,'market_fee_bps':100,'network_fee_credits':420},'/api/catalog':[{'sku':'s','kind':'goods'}],'/api/demand':{},'/api/restock':{'round':4,'now':100,'open':True,'opens_at':90,'closes_at':110},'/api/forum':[],'/api/inventory':{'start':5000,'storage_due_with_next_lot':0,'storage_per_day':0.12,'goods_lose_a_grade_every_hours':48,'units':[]}}
 try:
  httpx.get=lambda url,**kw:R(data[url.replace(kit.market,'')])
  httpx.post=lambda url,**kw:R({'result':'0x0' if kw['json']['method']=='eth_getTransactionCount' else '0x3e8'})
  r=run({},kit);e=json.loads(Path('state/shop/evidence.json').read_text());raw=json.loads(Path('state/shop/evidence_raw.json').read_text())
  assert r['errors']==[] and e['launch']['capital_credits']==5000 and e['rules']['storage_per_day_bps']==1200 and e['rules']['goods_hold_seconds']==172800 and e['fees']['seller_fixed']==210
  assert abs(e['next_supply_at']-time.time())<5 and raw['raw']['restock']['now']==100 and raw['restock_received_at'] and raw['rpc_nonce_latest']['result']=='0x0'
  httpx.post=lambda url,**kw:R({'result':'0x1'})
  r=run({},kit);assert r['nonce_latest']==1 and r['nonce_pending']==1
 finally:httpx.get=oldg;httpx.post=oldp
