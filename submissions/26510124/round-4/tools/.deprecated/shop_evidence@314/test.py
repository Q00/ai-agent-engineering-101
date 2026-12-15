def test(run,kit):
 import json
 from pathlib import Path
 d=Path('state/shop');d.mkdir(parents=True,exist_ok=True)
 (d/'evidence.json').write_text(json.dumps({'observed_at':1,'money':{},'forum_due_credits':None,'errors':['reconciliation: old']}))
 (d/'evidence_raw.json').write_text(json.dumps({'raw':{'chain':{}}}))
 (d/'reservations.json').write_text(json.dumps({'u':{'state':'reserved','checkout_jwt':'abc','payload':{'id':'co'}}}))
 r=run({},kit);e=json.loads((d/'evidence.json').read_text())
 assert r['status']=='incomplete' and r['reservations'][0]['id']=='co'
 assert e['money']['pending_outgoing_wei'] is None and e['forum_due_credits'] is None
 assert e['service']['unresolved']==[{'id':'co','kind':'uncertain_payment'}]
 assert e['observed_at']==1
