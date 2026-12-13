import json,uuid
from pathlib import Path
def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True);(p/'catalog').write_text(json.dumps({'items':[{'sku':'rice','grade':'B','name':'국산 쌀 5kg','price':11000},{'sku':'water','grade':'C','name':'생수','price':500}]}))
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'now':100000,'inventory_fixture':{'units':[{'unit':'1','sku':'rice','grade':'B','expires_at':110800},{'unit':'2','sku':'water','grade':'C','expires_at':100360}]},'ledger_fixture':[{'ts':99900,'kind':'settle','data':{'sku':'rice','grade':'B','amount':11500}}],'benchmark_fixture':{'top15':[{'sku':'rice'},{'sku':'water'}]},'check_fixture':{'forum_leads':[{'name':'김민수'}]}}
 r=run(a,kit);assert r['ok'];card=json.loads((p/'card').read_text());assert len(card['skills'])==3;assert all(isinstance(x,dict) and {'id','name','description'}<=set(x) for x in card['skills']);assert '인기15 보유:' in r['description'];assert r['text'].startswith('김민수님, ');assert run(dict(a,now=100299),kit)['forum']=='skipped: cooldown';assert run(dict(a,now=100301),kit)['forum']=='posted';return True
