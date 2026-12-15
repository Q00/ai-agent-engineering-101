def test(run,kit):
 import json
 from pathlib import Path
 from unittest.mock import patch
 d=Path('state/shop');d.mkdir(parents=True,exist_ok=True)
 (d/'evidence.json').write_text(json.dumps({'observed_at':1,'money':{},'forum_due_credits':None}))
 (d/'evidence_raw.json').write_text(json.dumps({'raw':{'chain':{'rpc':'https://rpc-testnet.maroo.io'}}}))
 (d/'reservations.json').write_text(json.dumps({'u':{'state':'reserved','checkout_jwt':'abc','payload':{'id':'co'}}}))
 class R:
  def __init__(self,v): self.v=v
  def raise_for_status(self): pass
  def json(self): return {'jsonrpc':'2.0','id':1,'result':self.v}
 def post(url,json,timeout): return R('0x0' if json['params'][1]=='latest' else '0x2')
 with patch('httpx.post',post): r=run({},kit)
 raw=json.loads((d/'evidence_raw.json').read_text()); e=json.loads((d/'evidence.json').read_text())
 assert raw['rpc_nonce_latest']['result']=='0x0' and raw['rpc_nonce_pending']['result']=='0x2'
 assert raw['rpc_wallet']==kit.address('shop') and e['observed_at']==1
 assert e['service']['unresolved']==[{'id':'co','kind':'uncertain_payment'}] and e['money']['pending_outgoing_wei'] is None and e['forum_due_credits'] is None
 assert r['status']=='incomplete' and r['reservations'][0]['error']=='no payment transaction hash'
