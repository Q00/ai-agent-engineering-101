import json
from pathlib import Path
from unittest.mock import patch

def test(run,kit):
 class R:
  def __init__(self,j):self.j=j
  def raise_for_status(self):pass
  def json(self):return self.j
 def get(url,**kw):
  p=url.rsplit('/',1)[-1];return R({'chain':{'rpc':'https://rpc-testnet.maroo.io','credit_wei':1000,'market_fee_bps':100,'network_fee_credits':420},'inventory':{'units':[],'start':5000,'storage_per_day':.12,'goods_lose_a_grade_every_hours':48,'storage_due_with_next_lot':0},'catalog':[],'demand':[], 'restock':{'round':4,'now':1000,'open':False,'opens_at':1100,'closes_at':1200},'forum':[],'ledger':[]}[p])
 def post(url,**kw):return R({'result':'0x0'})
 with patch('httpx.get',get),patch('httpx.post',post):result=run({},kit)
 e=json.loads(Path('state/shop/evidence.json').read_text());raw=json.loads(Path('state/shop/evidence_raw.json').read_text())
 assert e['next_supply_at']==int(raw['restock_received_at']+100)
 assert raw['raw']['restock']['now']==1000 and raw['observed_at']==e['observed_at']
 assert e['money']['pending_outgoing_wei'] is None and e['forum_due_credits'] is None
 assert e['service']['unresolved'][0]['id']=='reconciliation' and e['rules']['storage_per_day_bps']==1200
 assert raw['rpc_nonce_latest']['result']=='0x0' and result['status']=='incomplete'
