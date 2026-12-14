def test(run,kit):
 import json
 from pathlib import Path
 from unittest.mock import patch
 class R:
  def __init__(self,v):self.v=v
  def raise_for_status(self):pass
  def json(self):return self.v
 def get(url,**kw):
  p=url.split('/')[-1];return R({'chain':{'rpc':'https://rpc-testnet.maroo.io','credit_wei':1000,'market_fee_bps':100,'network_fee_credits':420},'inventory':{'start':5000,'units':[],'storage_due_with_next_lot':0,'storage_per_day':0.12,'goods_lose_a_grade_every_hours':48},'catalog':[],'demand':[],'restock':{'now':100,'open':False,'opens_at':110,'closes_at':290},'forum':[],'ledger':[]}[p])
 def post(url,**kw):return R({'result':'0x0' if kw['json']['method']=='eth_getTransactionCount' else '0x10'})
 with patch('httpx.get',get),patch('httpx.post',post):r=run({},kit)
 e=json.loads(Path('state/shop/evidence.json').read_text());raw=json.loads(Path('state/shop/evidence_raw.json').read_text())
 assert e['launch']['capital_credits']==5000 and e['launch']['acquired_units'] is None
 assert e['rules']=={'storage_per_day_bps':1200,'goods_hold_seconds':172800}
 assert e['money']['pending_outgoing_wei'] is None and e['forum_due_credits'] is None
 assert raw['rpc_nonce_latest']['result']=='0x0' and r['ledger_complete']
