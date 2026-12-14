from pathlib import Path
import json

def test(run,k):
 p=Path('tmp/test/notes.md')
 assert run({'rules':'TOOLS status','now':'old','failed':'none'},k)['written']
 assert not run({'now':'wipe'},k)['ok']
 assert run({'mode':'patch','section':'NOW','prefix':'old','line':'new'},k)['ok']
 assert 'new' in p.read_text(encoding='utf8')
 owner=Path('tmp/test/owner_limits.json')
 owner.write_text(json.dumps({'max_pay_per_day':6000000,'max_pay_per_call':100000,'max_loss_per_day':30000}))
 now=1800000000
 f={'/api/inventory':{'balance':None,'units':[]},'/api/ledger?after=-5000':[{'seq':1,'kind':'settle','ts':None,'data':{}}],'/api/ledger?after=1':[]}
 a={'mode':'limits','now':now,'restock_unit_cost':20000,'fixture':f}
 r=run(a,k)
 assert r['ok'] and r['balance']==0 and r['limits']['max_pay_per_day']==5030000 and r['limits']['max_pay_per_call']==60000
 f['/api/ledger?after=-5000']=[{'seq':1,'kind':'settle','ts':now,'data':{'shop':k.name,'amount':120000}},{'seq':2,'kind':'settle','ts':now,'data':{'shop':k.name,'amount':None}},{'seq':3,'kind':'settle','ts':now-86401,'data':{'shop':k.name,'amount':999999}}]
 f['/api/ledger?after=3']=[]
 r=run(a,k)
 assert r['ok'] and r['sales_24h']==120000 and r['limits']['base_pay_per_day']==150000 and r['limits']['max_pay_per_day']==5150000
 a['app_owner_limits']={'max_pay_per_day':5000000,'max_pay_per_call':40000}
 r=run(a,k)
 assert r['ok'] and r['limits']['max_pay_per_day']==5000000 and r['limits']['max_pay_per_call']==40000
 a['restock_unit_cost']=50000
 a.pop('app_owner_limits')
 r=run(a,k)
 assert r['ok'] and r['limits']['max_pay_per_call']==100000
