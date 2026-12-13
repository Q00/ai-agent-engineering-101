from pathlib import Path
import json

def test(run,k):
 p=Path('tmp/test/notes.md')
 def notes():return p.read_text(encoding='utf8')
 assert run({'rules':'TOOLS status','now':'FUNNEL old\nWANTED tea\nREVIEW 2026-11-30 08:00 credits=4800000\n18:07 이전 기록','failed':'none\n18:07 별도 기록'},k)['written']
 assert not run({'now':'wipe'},k)['ok']
 assert run({'mode':'patch','section':'NOW','prefix':'FUNNEL ','line':'FUNNEL new'},k)['ok']
 before=notes()
 assert run({'mode':'patch','section':'NOW','prefix':'18:07 ','line':'18:30 새 기록'},k)['ok']
 expected=before.replace('\n18:07 이전 기록\n','\n18:30 새 기록\n',1)
 assert notes()==expected and '18:07 별도 기록' in notes()
 assert not run({'mode':'patch','section':'FAILED','prefix':'18:30 ','line':'18:40 새 기록'},k)['ok'] and notes()==expected
 assert run({'mode':'patch','section':'NOW','prefix':'REVIEW 2026-11-30 08:00','line':'REVIEW 2026-11-30 09:00 credits=4805100'},k)['ok']
 t=notes();assert 'FUNNEL new\nWANTED tea' in t and 'TOOLS status' in t and 'FAILED\nnone' in t
 assert t.count('REVIEW ')==1 and 'REVIEW 2026-11-30 09:00 credits=4805100' in t
 assert not run({'mode':'patch','section':'NOW','prefix':'REVIEW 2026-11-30 08:00','line':'REVIEW 2026-11-30 10:00 credits=4806100'},k)['ok'] and notes()==t
 assert not run({'mode':'patch','section':'NOW','line':'a'*3000},k)['ok'] and notes()==t
 assert not run({'mode':'patch','section':'NOW','prefix':'FUNNEL ','line':'FUNNEL new\rWANTED overwritten'},k)['ok'] and notes()==t
 assert run({'mode':'patch','section':'NOW','prefix':'FUNNEL ','line':'FUNNEL 2026-11-30 23:59 m=124 i=2 c=2 s=1 today=3'},k)['ok']
 assert run({'mode':'patch','section':'NOW','prefix':'FUNNEL 2026-11-30 23:59','line':'FUNNEL 2026-12-01 00:01 m=125 i=3 c=2 s=1 today=0'},k)['ok']
 assert run({'mode':'patch','section':'FAILED','line':'11-30 transient error'},k)['ok']
 t=notes();assert t.count('FUNNEL ')==1 and 'FUNNEL 2026-12-01 00:01' in t and 'FAILED\nnone\n18:07 별도 기록\n11-30 transient error' in t and 'WANTED tea' in t and 'TOOLS status' in t
 n=1795868402
 row={'seq':1,'ts':n,'kind':'settle','round':4,'data':{'shop':k.shop_url,'amount':5100}}
 fixture={'/api/inventory':{'balance':4800000,'units':[{'cost':10000,'kind':'food','expires_at':n+4000},{'cost':2000,'kind':'goods','expires_at':None}]},'/api/ledger?after=-5000':{'entries':[row]},'/api/ledger?after=1':{'entries':[]}}
 (p.parent/'owner_limits.json').write_text(json.dumps({'max_pay_per_day':611364,'max_pay_per_call':470280,'max_loss_per_day':28216}))
 args={'mode':'limits','now':n,'fixture':fixture,'restock_unit_cost':4000,'app_owner_limits':{'max_pay_per_call':9000}}
 r=run(args,k)
 assert r['ok'] and r['book']==-188000 and r['sales_24h']==5100,r
 j=json.loads(Path('tmp/test/agent_limits.json').read_text());assert j['max_pay_per_call']==9000 and j['max_pay_per_day']==285100 and j['base_pay_per_day']==35100 and j['max_loss_per_day']==5000
 assert '250000' in j['reason']
 args['app_owner_limits']['max_pay_per_day']=150000
 r=run(args,k);assert r['limits']['max_pay_per_day']==150000 and r['limits']['base_pay_per_day']==35100,r
 return {'ok':True}
