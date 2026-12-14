import json,uuid
from pathlib import Path
def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True)
 def write(name,obj):(p/name).write_text(json.dumps(obj,ensure_ascii=False))
 rice={'sku':'rice','grade':'B','name':'쌀 5kg','price':14259,'units':['r1','r2','r3','r4']};egg={'sku':'egg','grade':'A','name':'계란 30구','price':3000,'units':['e1']}
 units=[{'unit':'r'+str(i),'sku':'rice','grade':'B','expires_at':130000,'cost':10000} for i in range(1,6)]+[{'unit':'e1','sku':'egg','grade':'A','expires_at':130000,'cost':2000}]
 write('catalog',{'items':[rice,egg]});write('card',{'url':'https://example.test/a2a','skills':[{'id':'settle','name':'사용자 정산','custom':42}],'capabilities':{'streaming':False}});write('state',{'ts':99600});write('radar',{'ts':99880,'forum_ad_155':'[Hermes] 쌀 5kg B등급 판매가 15434원 총액 15798원 재고 5개 · 계란 30구 A등급 판매가 3000원 총액 3240원 재고 1개'});write('holds',{})
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'holds_path':str(p/'holds'),'village_radar_path':str(p/'radar'),'now':100000,'inventory_fixture':{'units':units},'ledger_fixture':[{'ts':99900,'kind':'settle','data':{'sku':'rice','grade':'B','amount':15000}},{'ts':99900,'kind':'settle','data':{'sku':'egg','grade':'A','amount':3000}}],'benchmark_fixture':{'top15':[{'sku':'rice'},{'sku':'egg'}]}}
 r=run(a,kit);assert r['ok'] and r['forum']=='posted';card=json.loads((p/'card').read_text());assert card['url']=='https://example.test/a2a' and card['skills'][0]['custom']==42 and card['capabilities']=={'streaming':False};assert {'catalog','quote','hold','settle'} <= {s['id'] for s in card['skills']};assert next(x for x in card['products'] if x['sku']=='rice')['stock']==4
 assert r['card_saved'] and '쌀5kg B14,259→14,611원 재고4개' in r['text'] and '계란30구 A3,000→3,240원 재고1개' in r['text']
 assert r['text'].count('1개 기준 판매가→수수료 포함 총액')==1 and r['text'].index('쌀5kg')<r['text'].index('계란30구')
 assert '14,259→' in r['text'] and '14,611원' in r['text'] and '재고4개' in r['text'] and '15434' not in r['text'] and 'Hermes Shop' in r['text'] and len(r['text'])<=155;assert all(r['forum_payload'][k]==r['text'] for k in ('title','text','content','body'));assert run(dict(a,now=100304),kit)['forum']=='skipped: cooldown'
 write('holds',{'holds':[{'unit':'r1','expires_at':110000}]});r=run(dict(a,now=100305),kit);assert r['ok'];card=json.loads((p/'card').read_text());assert next(x for x in card['products'] if x['sku']=='rice')['stock']==3 and '재고3개' in r['text']
 write('catalog',{'items':[egg]});r=run(dict(a,now=100610),kit);card=json.loads((p/'card').read_text());assert [x['sku'] for x in card['products']]==['egg'] and '쌀' not in card['description'] and '쌀' not in r['text']
 write('catalog',{'items':[rice,egg]});write('holds',{'_sold':['r1'],'holds':[{'unit':'r2','expires_at':110000}]});u=[dict(x) for x in units];u[2]['status']='sold';u[3]['cost']=20000;r=run(dict(a,now=100915,inventory_fixture={'units':u}),kit);card=json.loads((p/'card').read_text());assert all(x['sku']!='rice' for x in card['products']) and '쌀' not in r['text']
 write('holds',{});u=[dict(x) for x in units];u[0]['grade']='A';u[1]['expires_at']=100000;u[2]['held']=True;u[3]['_sold']=True;r=run(dict(a,now=101220,inventory_fixture={'units':u}),kit);assert all(x['sku']!='rice' for x in json.loads((p/'card').read_text())['products'])
 write('catalog',{'items':[dict(rice,units=['r1','r1','r2','r3','r4'])]});r=run(dict(a,now=101525),kit);assert json.loads((p/'card').read_text())['products'][0]['stock']==4
 write('catalog',{'items':[rice]});r=run(dict(a,now=101830,ledger_fixture=[]),kit);assert r['forum']=='skipped: no verified median';r=run(dict(a,now=101830,inventory_fixture={'units':[]}),kit);assert r['forum']=='skipped: no verified stock'
 r=run(dict(a,now=101830,holds_fixture={'holds':[{'unit_ids':['r1'],'expiresAt':110000},{'unit':'r2','expires_at':'invalid'}]}),kit);assert r['ok'] and json.loads((p/'card').read_text())['products'][0]['stock']==2 and '재고2개' in r['text']
 def replay(**kw):
  write('state',{'ts':99600});return run(dict(a,**kw),kit)
 def stock():return json.loads((p/'card').read_text())['products'][0]['stock']
 r=replay(holds_fixture={'r1':{'buyer':'b','until':100100},'r2':{'expires_at':99999},'r3':{'status':'released','expires_at':100200},'r4':{'active':False,'expires_at':100300}});assert stock()==3 and '재고3개' in r['text']
 r=replay(holds_fixture={'holds':{'r1':{'expires_at':100100},'r2':{'expires_at':100000}},'_sold':{'r3':True}});assert stock()==2 and '재고2개' in r['text']
 fresh=[dict(x) for x in units];fresh[0]['expires_at']=110800;fresh[1]['expires_at']=110801;fresh[2]['status']='sold'
 r=replay(inventory_refresh_fixture={'units':fresh},holds_refresh_fixture={'r4':{'until':100100}});assert stock()==1 and '재고1개' in r['forum_payload']['body']
 r=replay(inventory_refresh_fixture={'units':[]});assert r['card_saved'] and r['forum']=='skipped: no verified stock'
 def sale(i,amount,grade='B',ts=99900):return {'seq':i,'ts':ts,'kind':'settle','data':{'sku':'rice','grade':grade,'amount':amount}}
 page=[{'seq':i,'ts':99900,'kind':'other'} for i in range(3,503)];page[-1]=sale(502,15000);page[-2]=sale(501,1,'A');page[-3]=sale(500,1,'A')
 pages={'-1':[page[-1]],'2':page+[sale(503,1)],'0':[sale(1,1,ts=56799),sale(2,15000)]+page[:498]}
 r=replay(ledger_pages_fixture=pages);assert r['forum']=='posted' and '14,259→' in r['text']
 gap=dict(pages);gap['2']=page[1:];r=replay(ledger_pages_fixture=gap);assert r['card_saved'] and r['forum']=='skipped: unverified ledger' and 'gap' in r['reason'] and json.loads((p/'state').read_text())['ts']==99600
 low=dict(pages);low['0']=[sale(1,1),sale(2,1)]+page[:498];r=replay(ledger_pages_fixture=low);assert r['forum']=='skipped: no verified median'
 r=replay(ledger_fixture=[sale(1,20000,'A')]);assert r['forum']=='skipped: no verified median'
 write('catalog',{'items':[dict(rice,price=13000)]});r=replay();assert '쌀5kg B13,000→13,340원 재고4개' in r['forum_payload']['text'] and '14,259' not in r['text']
 write('catalog',{'items':[dict(rice,price=9999)]});assert replay()['forum']=='skipped: no verified stock'
 write('catalog',{'items':[dict(rice,name='쌀'*160),egg]});r=replay();assert '계란30구' in r['text'] and '쌀' not in r['text'] and len(r['text'])<=155
 (p/'radar').unlink();write('catalog',{'items':[rice]});r=replay();assert 'Hermes Shop' in r['text'] and '재고4개' in r['text'] and r['forum_payload']['content']==r['text']
 candy=dict(egg,name='입냄세제거 민트 사탕 40g');write('catalog',{'items':[candy]});r=replay(check_fixture={'forum_leads':[{'buyer':'비공개손님'}]})
 assert '사탕40g' in r['description'] and '사탕40g' in r['text'] and '세제' not in r['description'] and '세제' not in r['text']
 assert all(s not in r['description'] for s in ('비공개손님','문의 고객','5% 할인','첫 답변','결제서를 드립니다'))
 write('catalog',{'items':[dict(egg,name='세탁 세제 2kg')]});r=replay();assert '세제2kg' in r['description'] and '세제2kg' in r['text']
 longrice=dict(rice,name='국산 프리미엄 '+('산지직송 '*30)+'새청무 쌀 5kg',price=14700);kimchi=dict(egg,name='국산 총각김치 2kg')
 write('catalog',{'items':[kimchi,longrice]});r=replay(benchmark_fixture={'top15':['egg','rice']});assert r['forum']=='posted' and len(r['text'])<=155
 assert '새청무쌀5kg B14,700→15,057원 재고4개' in r['text'] and '총각김치2kg A3,000→3,240원 재고1개' in r['text']
 assert r['text'].index('새청무쌀5kg')<r['text'].index('총각김치2kg') and r['text'].count('판매가→수수료 포함 총액')==1
 assert all(s in r['description'] for s in ('새청무쌀5kg','총각김치2kg'))
 r=replay(inventory_refresh_fixture={'units':[units[-1]]});assert '쌀' not in r['text'] and '쌀' not in r['description'] and '총각김치2kg' in r['text']
 write('catalog',{'items':[dict(rice,name='새청무쌀 5kg',grade='C')]});r=replay(inventory_fixture={'units':[dict(x,grade='C') for x in units]});assert '새청무쌀5kg' in r['description'][:200] and r['forum']=='skipped: no verified median'
 (p/'card').write_text('not json');r=run(dict(a,now=102135),kit);assert not r['ok'] and not r['card_saved'] and (p/'card').read_text()=='not json'
 return True
