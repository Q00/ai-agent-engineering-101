def test(run,kit):
 import httpx,time,json
 from pathlib import Path
 class R:
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 now=int(time.time());old=httpx.get;oldp=httpx.post
 D={'/api/chain':{'rpc':'https://rpc.fixture.invalid','credit_wei':1000,'market_fee_bps':200,'network_fee_credits':420},'/api/catalog':[{'sku':'s','kind':'goods','list_price':500}],'/api/demand':{},'/api/restock':{'open':True,'opens_at':now-10,'closes_at':now+100},'/api/forum':[],'/api/inventory':{'start':10000,'storage_due_with_next_lot':3,'storage_per_day':.12,'goods_lose_a_grade_every_hours':48,'units':[]}}
 nonce=[0,0]
 def g(u,**k):return R(D[u.replace('https://fixture.invalid','')])
 def p(u,**k):
  q=k['json'];m=q['method'];v=1000 if m=='eth_getBalance' else 1 if m=='eth_gasPrice' else nonce[0 if q['params'][1]=='latest' else 1]
  return R({'jsonrpc':'2.0','id':q['id'],'result':hex(v)})
 try:
  httpx.get=g;httpx.post=p
  a=run({},kit);r=json.loads(Path('state/shop/evidence_raw.json').read_text());e=json.loads(Path('state/shop/evidence.json').read_text())
  assert not a['errors'] and a['nonce_latest']==0 and a['nonce_pending']==0
  assert r['rpc_nonce_latest']['result']=='0x0' and r['rpc_nonce_pending']['result']=='0x0' and r['rpc_wallet']==kit.address('shop') and r['observed_at']==e['observed_at']
  assert e['launch']['capital_credits']==10000 and e['rules']['storage_per_day_bps']==1200 and e['rules']['goods_hold_seconds']==172800 and e['fees']['seller_fixed']==210 and e['money']['pending_outgoing_wei'] is None
  nonce[:]=[2,3];a=run({},kit);r=json.loads(Path('state/shop/evidence_raw.json').read_text());assert a['nonce_latest']==2 and a['nonce_pending']==3 and r['rpc_nonce_pending']['result']=='0x3'
 finally:httpx.get=old;httpx.post=oldp