def test(run,kit):
 import json
 from pathlib import Path
 d=Path('state/shop');d.mkdir(parents=True,exist_ok=True)
 (d/'refunds.json').write_text(json.dumps([{'id':'r','tx_hash':'0x'+'0'*64}]))
 (d/'evidence_raw.json').write_text(json.dumps({'observed_at':123,'raw':{'inventory':{'units':[]}},'reconciliation':{'complete':False}}))
 z=run({},kit)
 assert z['files']['state/shop/refunds.json'][0]['tx_hash']=='0x'+'0'*64
 assert z['raw_summary']['observed_at']==123 and z['raw_summary']['reconciliation']['complete'] is False
 assert not z['errors']