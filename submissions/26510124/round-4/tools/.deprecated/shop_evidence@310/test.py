def test(run,kit):
 import httpx,json,time
 from pathlib import Path
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 oldget,oldpost=httpx.get,httpx.post
 calls={'gas':0,'nonce':0}
 def get(url,**kw):
  p=url.rsplit('/',1)[-1];now=int(time.time())
  return R({'chain':{'rpc':'https://rpc-testnet.maroo.io','credit_wei':100,'market_fee_bps':100,'network_fee_credits':420},'catalog':[{'sku':'x','kind':'goods','list_price':1000}],'demand':{},'restock':{'now':now,'open':True,'opens_at':now-1,'closes_at':now+100},'forum':[],'inventory':{'start':5000,'units':[],'storage_due_with_next_lot':0,'storage_per_day':0.12,'goods_lose_a_grade_every_hours':48}}[p])
 def post(url,json,**kw):
  m=json['method']
  if m=='eth_gasPrice':
   calls['gas']+=1
   return R({'error':{'code':-1}} if calls['gas']%2 else {'result':'0x9'})
  if m=='eth_getTransactionCount':calls['nonce']+=1;return R({'result':'0x0' if calls['nonce']<=2 else '0x1'})
  return R({'result':'0x1388'})
 try:
  httpx.get=get;httpx.post=post
  a=run({},kit);e=json.loads(Path('state/shop/evidence.json').read_text());raw=json.loads(Path('state/shop/evidence_raw.json').read_text())
  assert a['gas_price_wei']==9 and len(a['gas_rpc_attempts'])==2 and e['money']['gas_reserve_wei']==2700000
  assert e['launch']['capital_credits']==5000 and e['rules']['storage_per_day_bps']==1200 and e['rules']['goods_hold_seconds']==172800 and e['fees']['seller_fixed']==210
  assert raw['rpc_nonce_latest']['result']=='0x0' and raw['rpc_nonce_pending']['result']=='0x0' and e['service']['unresolved']
  b=run({},kit);assert b['nonce_latest']==1 and b['nonce_pending']==1
 finally:httpx.get=oldget;httpx.post=oldpost
