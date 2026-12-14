import json,uuid
from pathlib import Path
def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True)
 xs=[{'sku':'rice1','grade':'C','name':'국산 쌀 5kg','price':9715},{'sku':'rice2','grade':'B','name':'햅쌀 2kg','price':11000},{'sku':'egg','grade':'A','name':'계란 20구','price':8000}]
 (p/'catalog').write_text(json.dumps({'items':xs}))
 inv={'units':[{'unit':x['sku'],'sku':x['sku'],'grade':x['grade'],'kind':'food','expires_at':110800} for x in xs]}
 ledger=[{'ts':99900,'kind':'settle','data':{'sku':x['sku'],'grade':x['grade'],'amount':x['price']+100}} for x in xs]
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'now':100000,'inventory_fixture':inv,'ledger_fixture':ledger,'forum_fixture':[],'benchmark_fixture':{'top15':[{'sku':'rice2'}]}}
 r=run(a,kit);assert r['ok'],r;d=r['description'];assert d.startswith('다시 오시면 5% 할인 · 쌀 5kg C등급 9715원'),d;assert '쌀 5kg C등급 9715원' in d[:60],d;assert r['forum']=='posted';assert json.loads((p/'card').read_text())['description']==d
 assert run(dict(a,now=100299),kit)['forum']=='skipped: cooldown';assert run(dict(a,now=100300),kit)['forum']=='posted'
 inv['units'][1]['held']=True;r=run(a,kit);assert r['description'].startswith('다시 오시면 5% 할인 · 쌀 5kg C등급 9715원'),r;assert '계란 20구 A등급 8000원' in r['description'],r
 inv['units'][0]['sold']=True;r=run(a,kit);assert '9715원' not in r['description'],r;assert r['description'].startswith('다시 오시면 5% 할인 · 계란 20구 A등급 8000원'),r
 assert not run(dict(a,card_path='card.json'),kit)['ok']
 return True