import json,uuid
from pathlib import Path
def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True)
 xs=[{'sku':'rice','grade':'B','name':'국산 쌀 5kg','price':11000},{'sku':'tissue','grade':'B','name':'크리넥스 휴지','price':17000}]
 (p/'catalog').write_text(json.dumps({'items':xs}))
 inv={'units':[{'unit':'1','sku':'rice','grade':'B','kind':'food','expires_at':110800},{'unit':'2','sku':'tissue','grade':'B','kind':'good','expires_at':110800}]}
 ledger=[{'ts':99900,'kind':'settle','data':{'sku':'rice','grade':'B','amount':11500}}]
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'now':100000,'inventory_fixture':inv,'ledger_fixture':ledger,'forum_fixture':[],'benchmark_fixture':{'top15':[{'sku':'rice','median_b':11500}]},'check_fixture':{}}
 r=run(a,kit);assert r['ok'],r;assert '인기15 보유: 쌀 5kg' in r['description'];assert r['forum']=='posted';assert r['text'].startswith('쌀 5kg B등급');assert run(dict(a,now=100299),kit)['forum']=='skipped: cooldown';assert run(dict(a,now=100300),kit)['forum']=='posted';assert not run(dict(a,card_path='card.json'),kit)['ok'];return True
