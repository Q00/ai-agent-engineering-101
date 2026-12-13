from pathlib import Path
import json

def test(run,k):
 p=Path('tmp/test/notes.md')
 assert run({'rules':'TOOLS status','now':'old','failed':'none'},k)['written']
 assert not run({'now':'wipe'},k)['ok']
 assert run({'mode':'patch','section':'NOW','prefix':'old','line':'new'},k)['ok']
 assert 'new' in p.read_text(encoding='utf8')
 Path('tmp/test/owner_limits.json').write_text(json.dumps({'max_pay_per_day':5000000,'max_pay_per_call':100000,'max_loss_per_day':30000}))
 f={'/api/inventory':{'balance':None,'units':[]},'/api/ledger?after=-5000':[{'seq':1,'kind':'settle','ts':None,'data':{}}],'/api/ledger?after=1':[]}
 r=run({'mode':'limits','now':1800000000,'restock_unit_cost':20000,'fixture':f},k)
 assert r['ok'] and r['balance']==0 and r['limits']['max_pay_per_day']==5000000 and r['limits']['max_pay_per_call']==100000
