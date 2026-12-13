import json,uuid
from pathlib import Path
def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True)
 def write(name,obj):(p/name).write_text(json.dumps(obj,ensure_ascii=False))
 rice={'sku':'rice','grade':'B','name':'쌀 5kg','price':14259,'units':['r1','r2','r3','r4']};egg={'sku':'egg','grade':'A','name':'계란 30구','price':3000,'units':['e1']}
 units=[{'unit':'r'+str(i),'sku':'rice','grade':'B','expires_at':110000,'cost':10000} for i in range(1,6)]+[{'unit':'e1','sku':'egg','grade':'A','expires_at':110000,'cost':2000}]
 write('catalog',{'items':[rice,egg]});write('card',{'url':'https://example.test/a2a','skills':[{'id':'settle','name':'사용자 정산','custom':42}],'capabilities':{'streaming':False}});write('state',{'ts':99600});write('radar',{'ts':99880,'forum_ad_155':'[Hermes] 쌀 5kg B등급 판매가 15434원 총액 15798원 재고 5개'});write('holds',{})
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'holds_path':str(p/'holds'),'village_radar_path':str(p/'radar'),'now':100000,'inventory_fixture':{'units':units},'ledger_fixture':[{'ts':99900,'kind':'settle','data':{'sku':'rice','grade':'B','amount':15000}},{'ts':99900,'kind':'settle','data':{'sku':'egg','grade':'A','amount':3000}}],'benchmark_fixture':{'top15':[{'sku':'rice'},{'sku':'egg'}]}}
 r=run(a,kit);assert r['ok'] and r['forum']=='posted';card=json.loads((p/'card').read_text());assert card['url']=='https://example.test/a2a' and card['skills'][0]['custom']==42 and card['capabilities']=={'streaming':False};assert {'catalog','quote','hold','settle'} <= {s['id'] for s in card['skills']};assert next(x for x in card['products'] if x['sku']=='rice')['stock']==4
 assert '14259원' in r['text'] and '14611원' in r['text'] and '재고 4개' in r['text'] and '15434' not in r['text'] and 'Hermes Shop' in r['text'] and len(r['text'])<=155;assert all(r['forum_payload'][k]==r['text'] for k in ('title','text','content','body'));assert run(dict(a,now=100304),kit)['forum']=='skipped: cooldown'
 write('holds',{'holds':[{'unit':'r1','expires_at':110000}]});r=run(dict(a,now=100305),kit);assert r['ok'];card=json.loads((p/'card').read_text());assert next(x for x in card['products'] if x['sku']=='rice')['stock']==3 and '재고 3개' in r['text']
 write('catalog',{'items':[egg]});r=run(dict(a,now=100610),kit);card=json.loads((p/'card').read_text());assert [x['sku'] for x in card['products']]==['egg'] and '쌀' not in card['description'] and '쌀' not in r['text']
 write('catalog',{'items':[rice,egg]});write('holds',{'_sold':['r1'],'holds':[{'unit':'r2','expires_at':110000}]});u=[dict(x) for x in units];u[2]['status']='sold';u[3]['cost']=20000;r=run(dict(a,now=100915,inventory_fixture={'units':u}),kit);card=json.loads((p/'card').read_text());assert all(x['sku']!='rice' for x in card['products']) and '쌀' not in r['text']
 write('holds',{});u=[dict(x) for x in units];u[0]['grade']='A';u[1]['expires_at']=100000;u[2]['held']=True;u[3]['_sold']=True;r=run(dict(a,now=101220,inventory_fixture={'units':u}),kit);assert all(x['sku']!='rice' for x in json.loads((p/'card').read_text())['products'])
 write('catalog',{'items':[dict(rice,units=['r1','r1','r2','r3','r4'])]});r=run(dict(a,now=101525),kit);assert json.loads((p/'card').read_text())['products'][0]['stock']==4
 write('catalog',{'items':[rice]});r=run(dict(a,now=101830,ledger_fixture=[]),kit);assert r['forum']=='skipped: no verified median';r=run(dict(a,now=101830,inventory_fixture={'units':[]}),kit);assert r['forum']=='skipped: no verified stock'
 r=run(dict(a,now=101830,holds_fixture={'holds':[{'unit_ids':['r1'],'expiresAt':110000},{'unit':'r2','expires_at':'invalid'}]}),kit);assert r['ok'] and json.loads((p/'card').read_text())['products'][0]['stock']==2 and '재고 2개' in r['text']
 (p/'card').write_text('not json');r=run(dict(a,now=102135),kit);assert not r['ok'] and (p/'card').read_text()=='not json'
 return True
