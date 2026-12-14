import json,uuid
from pathlib import Path
def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True)
 xs=[{'sku':'rice1','grade':'C','name':'국산 쌀 5kg','price':9715,'units':['stale']},{'sku':'rice2','grade':'C','name':'햅쌀 5kg','price':12115,'units':['c2']},{'sku':'rice2','grade':'B','name':'햅쌀 5kg','price':13000,'units':['b']},{'sku':'egg','grade':'A','name':'계란 20구','price':8000,'units':['a']},{'sku':'rice3','grade':'B','name':'쌀 2kg','price':14608,'units':['r2']}]
 (p/'catalog').write_text(json.dumps({'items':xs}))
 inv={'units':[{'unit':('c1' if x['sku']=='rice1' else x['units'][0]),'sku':x['sku'],'grade':x['grade'],'kind':'food','expires_at':110800} for x in xs]}
 ledger=[{'ts':99900,'kind':'settle','data':{'sku':x['sku'],'grade':x['grade'],'amount':x['price']+100}} for x in xs]
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'now':100000,'inventory_fixture':inv,'ledger_fixture':ledger,'forum_fixture':[],'benchmark_fixture':{'top15':[{'sku':'rice2'}]}}
 r=run(a,kit);assert r['ok'],r;d=r['description'];assert d.startswith('다시 오시면 5% 할인 · 쌀 5kg C등급 9715원'),d;assert '쌀 5kg C등급 9715원' in d[:60],d;assert d.count('쌀 5kg C등급')==1,d;assert r['forum']=='posted';assert json.loads((p/'card').read_text())['description']==d
 assert run(dict(a,now=100299),kit)['forum']=='skipped: cooldown';assert run(dict(a,now=100300),kit)['forum']=='posted'
 ledger[:]=[e for e in ledger if e['data']['sku']!='rice1'];r=run(a,kit);assert '쌀 5kg C등급 9715원' in r['description'][:60],r
 inv['units'][0]['held']=True;r=run(a,kit);assert '9715원' not in r['description'] and '쌀 5kg C등급 12115원' in r['description'][:60],r
 inv['units'][1]['sold']=True;r=run(a,kit);assert r['description'].startswith('다시 오시면 5% 할인 · 쌀 5kg B등급 13000원'),r
 inv['units'][2]['held']=True;r=run(a,kit);assert '쌀 2kg B등급' in r['description'],r
 inv['units'][4]['held']=True;r=run(a,kit);assert r['description'].startswith('다시 오시면 5% 할인 · 계란 20구 A등급'),r
 assert not run(dict(a,card_path='card.json'),kit)['ok']
 xs=[{'sku':'rice','grade':'C','name':'쌀 12345678901234567890kg','price':9715,'units':['r']},{'sku':'hero','grade':'B','name':'가나다라마바사아자차카타파하','price':123456789,'units':['h']}]
 (p/'catalog').write_text(json.dumps({'items':xs}));a['inventory_fixture']={'units':[{'unit':x['units'][0],'sku':x['sku'],'grade':x['grade']} for x in xs]};a['ledger_fixture']=[{'ts':99900,'kind':'settle','data':{'sku':'hero','grade':'B','amount':123456789}}];a['benchmark_fixture']={'top15':[{'sku':'hero'}]}
 r=run(a,kit);assert r['ok'] and '쌀 12345678901234567890kg C등급 9715원' in r['description'][:60],r
 xs=[{'sku':'z','grade':'C','name':'쌀 5kg','price':1000},{'sku':'a','grade':'B','name':'쌀 2kg','price':1000}];(p/'catalog').write_text(json.dumps({'items':xs}));a['inventory_fixture']={'units':[{'unit':x['sku'],'sku':x['sku'],'grade':x['grade']} for x in xs]};a['ledger_fixture']=[];a['benchmark_fixture']={}
 r=run(a,kit);assert r['ok'] and r['description'].startswith('다시 오시면 5% 할인 · 쌀 2kg B등급 1000원'),r
 return True