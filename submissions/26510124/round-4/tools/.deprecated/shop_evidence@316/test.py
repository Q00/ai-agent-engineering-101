def test(run,kit):
 import json,time
 from pathlib import Path
 from unittest.mock import patch
 d=Path('state/shop'); d.mkdir(parents=True,exist_ok=True); now=int(time.time()); addr=kit.address('shop')
 chain={'rpc':'https://rpc-testnet.maroo.io','credit_wei':1000,'market_fee_bps':100,'network_fee_credits':420}
 files={'evidence.json':{'forum_due_credits':None,'service':{'unresolved':[{'id':'old','kind':'refund_due'}]}},'evidence_raw.json':{'raw':{'ledger':[{'seq':1}]}},'observed.json':{'observed_at':now,'errors':[],'raw_responses':{'chain':chain,'inventory':{'start':5000,'storage_due_with_next_lot':12,'storage_per_day':0.12,'goods_lose_a_grade_every_hours':48}},'catalog':{'S':{}},'units':[]},'balance.json':{'at':now,'shop_addr':addr,'balance_wei':4000,'credit_wei':1000},'reservations.json':{'u':{'state':'reserved','checkout_jwt':'abc','payload':{'id':'co'}}}}
 for n,v in files.items(): (d/n).write_text(json.dumps(v))
 class R:
  def __init__(self,v): self.v=v
  def raise_for_status(self): pass
  def json(self): return {'jsonrpc':'2.0','id':1,'result':self.v}
 def post(url,json,timeout): return R('0x0' if json['params'][1]=='latest' else '0x2')
 with patch('httpx.post',post): out=run({},kit)
 e=json.loads((d/'evidence.json').read_text()); raw=json.loads((d/'evidence_raw.json').read_text())
 assert e['observed_at']==now and e['money']['balance_wei']==4000 and e['money']['pending_outgoing_wei'] is None
 assert e['fees']=={'seller_bps':100,'seller_fixed':210} and e['rules']=={'storage_per_day_bps':1200,'goods_hold_seconds':172800}
 assert e['launch']['capital_credits']==5000 and e['storage_due_credits']==12 and e['forum_due_credits'] is None
 assert raw['raw']['ledger']==[{'seq':1}] and raw['rpc_nonce_latest']['result']=='0x0' and raw['rpc_nonce_pending']['result']=='0x2'
 assert len(e['service']['unresolved'])==2 and out['reservations'][0]['error']=='no payment transaction hash'
