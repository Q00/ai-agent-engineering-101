def test(run,kit):
 import json,time,httpx
 from pathlib import Path
 class R:
  def __init__(self,x): self.x=x
  def raise_for_status(self): pass
  def json(self): return self.x
 now=int(time.time()); old=httpx.get; oldp=httpx.post
 data={'/api/chain':{'rpc':'https://rpc.fixture.invalid','credit_wei':1000,'market_fee_bps':200,'network_fee_credits':420},'/api/catalog':[{'sku':'s','kind':'goods','list_price':500}],'/api/demand':{},'/api/restock':{'open':True,'opens_at':now-10,'closes_at':now+100},'/api/forum':[],'/api/inventory':{'start':10000,'units':[],'storage_due_with_next_lot':3,'storage_per_day':0.12,'goods_lose_a_grade_every_hours':48}}
 def g(url,**kw): return R(data[url.replace('https://fixture.invalid','')])
 def p(url,**kw):
  return R({'result':'0x3e8' if kw['json']['method']=='eth_getBalance' else '0x1'})
 httpx.get=g;httpx.post=p
 try:
  r=run({},kit); e=json.loads(Path('state/shop/evidence.json').read_text()); assert e['launch']['capital_credits']==10000; assert e['fees']['seller_fixed']==210; assert e['rules']['storage_per_day_bps']==1200; assert e['rules']['goods_hold_seconds']==172800; assert e['money']['pending_outgoing_wei']==0
 finally: httpx.get=old;httpx.post=oldp