import json,uuid
from pathlib import Path
def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True)
 xs=[{'sku':'rice1','grade':'C','name':'국산 쌀 5kg','price':9715,'units':['c1']},{'sku':'rice2','grade':'C','name':'햅쌀 5kg','price':12115,'units':['c2']},{'sku':'rice2','grade':'B','name':'햅쌀 5kg','price':13000,'units':['b']},{'sku':'egg','grade':'A','name':'계란 20구','price':8000,'units':['a']},{'sku':'tea','grade':'B','name':'둥굴레차','price':9000,'units':['t']}]
 (p/'catalog').write_text(json.dumps({'items':xs}))
 inv={'units':[{'unit':u,'sku':x['sku'],'grade':x['grade'],'kind':'food','expires_at':110800} for x in xs for u in x['units']]}
 ledger=[{'ts':99900,'kind':'settle','data':{'sku':x['sku'],'grade':x['grade'],'amount':x['price']+100 if x['sku']!='tea' else 1000}} for x in xs]
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'now':100000,'inventory_fixture':inv,'ledger_fixture':ledger,'forum_fixture':[],'benchmark_fixture':{'top15':[{'sku':'rice2'}]}}
 r=run(a,kit);assert r['ok'],r
 d=r['description'];assert d.startswith('다시 오시면 5% 할인 · 쌀 5kg C등급 9715원'),d
 assert '쌀 5kg C등급 9715원' in d[:60] and d.count('쌀 5kg C등급')==1 and '12115원' not in d,d
 assert '떨이 · 위 쌀 97115원 (남은 3시간)' not in d and '떨이 · 위 쌀 9715원 (남은 3시간)' in d,d
 assert d.index('계란 20구 A등급')<d.index('둥굴레차 B등급'),d
 assert r['forum']=='posted' and 'credits' in r['text'],r
 assert run(dict(a,now=100299),kit)['forum']=='skipped: cooldown'
 assert run(dict(a,now=100300),kit)['forum']=='posted'
 inv['units'][0]['held']=True
 r=run(a,kit);assert '쌀 5kg C등급 12115원' in r['description'][:60] and '9715원' not in r['description'],r
 inv['units'][1]['sold']=True
 r=run(a,kit);assert '쌀 5kg B등급 13000원' in r['description'][:60] and '12115원' not in r['description'],r
 xs2=[{'sku':'long','grade':'B','name':'아주긴상품이름가나다라마바사아자차카타파하','price':123456789,'units':['long']},{'sku':'rice','grade':'C','name':'쌀 5kg','price':9715,'units':['rice']}]
 (p/'catalog').write_text(json.dumps({'items':xs2}))
 inv2={'units':[{'unit':x['units'][0],'sku':x['sku'],'grade':x['grade'],'kind':'food','expires_at':110800} for x in xs2]}
 led2=[{'ts':99900,'kind':'settle','data':{'sku':'long','grade':'B','amount':123456789}}]
 r=run(dict(a,inventory_fixture=inv2,ledger_fixture=led2),kit);assert r['ok'] and r['description'].startswith('다시 오시면 5% 할인 · 쌀 5kg C등급 9715원'),r
 xs3=[{'sku':'cheap','grade':'B','name':'쌀 5kg','price':9715,'units':['cheap']},{'sku':'dear','grade':'B','name':'햅쌀 5kg','price':12000,'units':['dear']}]
 (p/'catalog').write_text(json.dumps({'items':xs3}))
 inv3={'units':[{'unit':x['units'][0],'sku':x['sku'],'grade':x['grade'],'kind':'food','expires_at':110800} for x in xs3]}
 led3=[{'ts':99900,'kind':'settle','data':{'sku':'dear','grade':'B','amount':12000}}]
 r=run(dict(a,inventory_fixture=inv3,ledger_fixture=led3),kit);assert r['ok'] and '쌀 5kg B등급 9715원' in r['description'][:60] and '쌀 5kg B등급 12000원' not in r['description'],r
 xs4=[{'sku':'r2','grade':'C','name':'쌀 2kg','price':3666,'units':['r2']},{'sku':'r5','grade':'C','name':'쌀 5kg','price':9715,'units':['r5']}]
 (p/'catalog').write_text(json.dumps({'items':xs4}))
 inv4={'units':[{'unit':x['units'][0],'sku':x['sku'],'grade':x['grade'],'kind':'food','expires_at':110800} for x in xs4]}
 r=run(dict(a,inventory_fixture=inv4,ledger_fixture=[]),kit);assert r['ok'] and r['description'].startswith('다시 오시면 5% 할인 · 쌀 2kg C등급 3666원'),r
 assert not run(dict(a,card_path='card.json'),kit)['ok']
 return True