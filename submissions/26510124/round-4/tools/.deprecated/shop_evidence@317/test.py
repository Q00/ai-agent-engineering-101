def test(run,kit):
 import json,time
 from pathlib import Path
 from unittest.mock import patch
 d=Path('state/shop'); d.mkdir(parents=True,exist_ok=True); now=int(time.time())
 def save(name,obj): (d/name).write_text(json.dumps(obj))
 save('evidence.json',{'catalog':{'sku1':{'kind':'food','unit_cost_credits':100},'huge':{'description':'x'*600000}},'units':[{'sku':'sku1'}],'service':{'unresolved':[{'id':'old','kind':'uncertain_payment'}]}})
 save('observed.json',{'observed_at':now,'raw_responses':{'chain':{'rpc':'https://rpc-testnet.maroo.io','credit_wei':100,'market_fee_bps':100,'network_fee_credits':420},'inventory':{'start':5000000,'storage_per_day':0.12,'goods_lose_a_grade_every_hours':48,'storage_due_with_next_lot':3}},'errors':[]})
 save('balance.json',{'shop_addr':kit.address('shop'),'at':now,'balance_wei':12345,'credit_wei':100})
 save('reservations.json',{'unit1':{'state':'reserved','payload':{'id':'checkout1'},'checkout_jwt':'abc'}})
 class Response:
  def raise_for_status(self): pass
  def json(self): return {'jsonrpc':'2.0','id':1,'result':'0x2'}
 with patch('httpx.post',return_value=Response()): out=run({},kit)
 e=json.loads((d/'evidence.json').read_text()); raw=json.loads((d/'evidence_raw.json').read_text())
 assert out['status']=='incomplete' and len((d/'evidence.json').read_bytes())<500000
 assert e['catalog']['sku1']['unit_cost_credits']==100 and 'huge' not in e['catalog']
 assert e['money']['balance_wei']==12345 and e['money']['pending_outgoing_wei'] is None
 assert e['fees']=={'seller_bps':100,'seller_fixed':210} and e['rules']=={'storage_per_day_bps':1200,'goods_hold_seconds':172800}
 assert e['launch']['capital_credits']==5000000 and e['storage_due_credits']==3
 assert {x['id'] for x in e['service']['unresolved']}=={'checkout1','old'}
 assert raw['rpc_nonce_latest']['result']=='0x2' and raw['rpc_nonce_pending']['result']=='0x2' and raw['observed_at']==e['observed_at']
 class Zero(Response):
  def json(self): return {'jsonrpc':'2.0','id':1,'result':'0x0'}
 with patch('httpx.post',return_value=Zero()): run({},kit)
 raw=json.loads((d/'evidence_raw.json').read_text()); assert raw['rpc_nonce_latest']['result']=='0x0'
