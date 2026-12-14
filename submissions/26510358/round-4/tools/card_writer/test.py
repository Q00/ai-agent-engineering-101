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
 assert r['card_saved'] and '쌀 5kg B14,259→14,611원 재고4개' in r['text'] and '계란30구 A3,000→3,240원 재고1개' in r['text']
 assert r['text'].count('1개 기준 판매가→수수료 포함 총액')==1 and r['text'].index('쌀 5kg')<r['text'].index('계란30구')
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
 write('catalog',{'items':[dict(rice,price=13000)]});r=replay();assert '쌀 5kg B13,000→13,340원 재고4개' in r['forum_payload']['text'] and '14,259' not in r['text']
 write('catalog',{'items':[dict(rice,price=9999)]});assert replay()['forum']=='skipped: no verified stock'
 write('catalog',{'items':[dict(rice,name='쌀'*160),egg]});r=replay();assert '계란30구' in r['text'] and '쌀' not in r['text'] and len(r['text'])<=155
 (p/'radar').unlink();write('catalog',{'items':[rice]});r=replay();assert 'Hermes Shop' in r['text'] and '재고4개' in r['text'] and r['forum_payload']['content']==r['text']
 candy=dict(egg,name='입냄세제거 민트 사탕 40g');write('catalog',{'items':[candy]});r=replay(check_fixture={'forum_leads':[{'buyer':'비공개손님'}]})
 assert '사탕40g' in r['description'] and '사탕40g' in r['text'] and '세제' not in r['description'] and '세제' not in r['text']
 assert all(s not in r['description'] for s in ('비공개손님','문의 고객','5% 할인','첫 답변','결제서를 드립니다'))
 write('catalog',{'items':[dict(egg,name='세탁 세제 2kg')]});r=replay();assert '세제2kg' in r['description'] and '세제2kg' in r['text']
 longrice=dict(rice,name='국산 프리미엄 '+('산지직송 '*30)+'새청무 쌀 5kg',price=14700);kimchi=dict(egg,name='국산 총각김치 2kg')
 write('catalog',{'items':[kimchi,longrice]});r=replay(benchmark_fixture={'top15':['egg','rice']});assert r['forum']=='posted' and len(r['text'])<=155
 assert '새청무 쌀 5kg B14,700→15,057원 재고4개' in r['text'] and '총각김치2kg A3,000→3,240원 재고1개' in r['text']
 assert r['text'].index('새청무 쌀 5kg')<r['text'].index('총각김치2kg') and r['text'].count('판매가→수수료 포함 총액')==1
 assert all(s in r['description'] for s in ('새청무 쌀 5kg','총각김치2kg'))
 r=replay(inventory_refresh_fixture={'units':[units[-1]]});assert '쌀' not in r['text'] and '쌀' not in r['description'] and '총각김치2kg' in r['text']
 write('catalog',{'items':[dict(rice,name='새청무쌀 5kg',grade='C')]});r=replay(inventory_fixture={'units':[dict(x,grade='C') for x in units]});assert '새청무 쌀 5kg' in r['description'][:200] and r['forum']=='skipped: no verified median'
 guide='결제서 한 장을 막 받은 경우에만 buy에 가게 이름만 쓸 수 있습니다.'
 assert guide in r['description'][:200]
 write('catalog',{'items':[dict(rice,name='쌀'*220)]});assert guide in replay()['description'][:200]
 tea={'sku':'tea','name':'동서 둥굴레차 50T 60g','grade':'B','price':3776,'stock':2,'units':['t1','t2'],'warranty_hours':6}
 tu=[{'unit':'t1','sku':'tea','grade':'B','cost':3500,'expires_at':128801,'seller_fee':100},{'unit':'t2','sku':'tea','grade':'B','cost':3600,'expires_at':125199,'seller_fee':100}]
 def tea_run(grade='B',name=None,inventory=None,amounts=(3800,3776,3900),extra=None,**kw):
  item=dict(tea,grade=grade,name=name or tea['name']);item.update(extra or {})
  write('catalog',{'items':[item]})
  inventory=[dict(u,grade=grade) for u in tu] if inventory is None else inventory
  trades=[{'ts':99900,'kind':'settle','data':{'sku':'tea','grade':grade,'amount':v}} for v in amounts]
  opts={'inventory_fixture':{'units':inventory},'benchmark_fixture':{'top15':['tea']},'ledger_fixture':trades};opts.update(kw)
  return replay(**opts)
 r=tea_run();assert r['forum']=='posted' and stock()==2 and '동서 둥굴레차 50T 60g B등급 3776원 재고 2개' in r['description'][:200]
 assert '동서 둥굴레차 50T 60g B3,776→4,023원 재고2개 남은 기한 6시간' in r['text'] and guide in r['description'][:200]
 r=tea_run(name='동서 둥굴레차 50T 60g x 2팩');assert '50T 60g x 2팩' in r['text'] and '50T 60g x 2팩' in r['description']
 r=tea_run(inventory=[tu[0],dict(tu[1],expires_at=None)]);assert '남은 기한' not in r['text'] and '재고2개' in r['text']
 r=tea_run(holds_refresh_fixture={'t2':{'until':100100}});assert '재고1개 남은 기한 8시간' in r['text']
 assert tea_run(extra={'price':3901})['forum']=='skipped: no verified median'
 assert tea_run(amounts=(3000,3100,4000))['forum']=='skipped: no verified median'
 assert tea_run(inventory=[dict(u,expires_at=110800) for u in tu])['forum']=='skipped: no verified stock'
 ct=[dict(u,grade='C') for u in tu]
 r=tea_run('C');assert r['forum']=='posted' and stock()==2 and '동서 둥굴레차 50T 60g C등급 3,776→4,023원 재고2개 남은 기한 6시간' in r['text'] and '동서 둥굴레차 50T 60g C등급 3776원' in r['description'][:200]
 assert tea_run('C',inventory=[ct[0],dict(ct[1],expires_at=121600)])['forum']=='posted'
 for changes in ({'inventory':[ct[0],dict(ct[1],expires_at=121599)]},{'inventory':[ct[0],dict(ct[1],expires_at=None)]},{'inventory':[ct[0],dict(ct[1],cost=3700)]},{'inventory':[ct[0],dict(ct[1],seller_fee=None)]},{'inventory':[ct[0],dict(ct[1],cost=None)]},{'holds_refresh_fixture':{'t2':{'until':100100}}},{'amounts':(3900,4000)},{'amounts':(3000,3500,4000)},{'extra':{'warranty_hours':7}},{'extra':{'warranty_hours':None}},{'extra':{'price':3901}},{'extra':{'sellable':False}}):
  r=tea_run('C',**changes);assert r['forum'].startswith('skipped:') and 'text' not in r
 badsales=[{'ts':99900,'kind':'settle','data':{'sku':'tea','grade':'C','amount':4000}} for _ in range(2)]
 for change in ({'ts':56799},{'data':{'sku':'tea','grade':'B','amount':4000}},{'data':{'sku':'other','grade':'C','amount':4000}}):
  assert tea_run('C',ledger_fixture=badsales+[dict(badsales[0],**change)])['forum']=='skipped: no verified median'
 write('catalog',{'items':[tea,dict(tea,grade='C',units=['c1','c2'])]})
 r=replay(inventory_fixture={'units':tu+[dict(u,unit='c'+str(i)) for i,u in enumerate(ct,1)]},benchmark_fixture={'top15':['tea']},ledger_fixture=badsales+[badsales[0]])
 assert r['forum']=='skipped: no verified median'
 for grade in ('B','C'):
  normal=tea_run(grade);assert normal['forum']=='posted' and '50T 60g' in normal['text'] and '남은 기한 6시간' in normal['text']
  for target in (155,156):
   padding='가'*(target-len(normal['text']));name=padding+tea['name']
   expected=normal['text'].replace(tea['name'],name);assert len(expected)==target
   r=tea_run(grade,name=name);assert stock()==2 and name in r['description']
   if target==155:assert r['forum']=='posted' and r['text']==expected and len(r['text'])==155
   elif grade=='B':assert r['forum']=='posted' and r['text']==expected.removesuffix(' 남은 기한 6시간') and len(r['text'])<=155
   else:assert r['forum']=='skipped: no advertisement fits' and 'text' not in r
 write('catalog',{'items':[dict(longrice,name='독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종'),dict(tea,grade='C')]})
 r=replay(inventory_fixture={'units':units+ct},benchmark_fixture={'top15':['rice','tea']},ledger_fixture=a['ledger_fixture']+badsales+[badsales[0]])
 assert '새청무 쌀 5kg B등급 14700원' in r['description'][:200] and '동서 둥굴레차 50T 60g C등급 3776원' in r['description'][:200] and guide in r['description'][:200]
 assert '새청무 쌀 5kg B14,700' in r['text'] and '동서 둥굴레차 50T 60g C등급' in r['text'] and len(r['text'])<=155
 noodle={'sku':'noodle','name':'군산 엄마손 칼국수 3인세트 (면3팩과 소스)','grade':'B','price':5756,'units':['n1']}
 nu={'unit':'n1','sku':'noodle','grade':'B','expires_at':130000,'cost':5000}
 rb=dict(longrice,price=13546,units=['r1','r2']);rc=dict(rb,grade='C',price=12958,units=['rc'])
 mixed=[dict(tea,grade='C'),rc,egg,noodle,rb]
 live=units+ct+[dict(units[0],unit='rc',grade='C'),nu]
 opts={'inventory_fixture':{'units':live},'benchmark_fixture':{'top15':['tea','egg','rice','noodle']},'ledger_fixture':[a['ledger_fixture'][0]]}
 write('catalog',{'items':mixed});r=replay(**opts);desc=r['description'];front=desc[:160]
 rice_line='새청무 쌀 5kg B등급 13546원 재고 2개';noodle_line=noodle['name']+' B등급 5756원 재고 1개'
 assert front.startswith(guide) and rice_line in front and noodle_line in front
 assert desc.index(rice_line)<desc.index(noodle_line)<desc.index('새청무 쌀 5kg C등급') and desc.index(noodle_line)<desc.index('동서 둥굴레차 50T 60g C등급')
 assert '칼국수3팩' not in desc and '면3팩과 소스' in front and '남은 기한' in desc
 assert r['forum']=='posted' and '새청무 쌀 5kg B13,546→13,891원 재고2개' in r['text'] and '칼국수' not in r['text'] and '둥굴레차' not in r['text'] and len(r['text'])<=155
 assert json.loads((p/'card').read_text())['description']==desc
 for change in ({'inventory_refresh_fixture':{'units':live[:-1]}},{'holds_refresh_fixture':{'n1':{'until':100180}}},{'holds_refresh_fixture':{'_sold':['n1']}},{'inventory_refresh_fixture':{'units':live[:-1]+[dict(nu,grade='A')]}},{'inventory_refresh_fixture':{'units':live[:-1]+[dict(nu,expires_at=110800)]}},{'inventory_refresh_fixture':{'units':live[:-1]+[dict(nu,sold=True)]}},{'inventory_refresh_fixture':{'units':live[:-1]+[dict(nu,sellable=False)]}}):
  r=replay(**dict(opts,**change));assert r['card_saved'] and '칼국수' not in r['description'] and rice_line in r['description'][:160] and r['forum']=='posted'
  assert all(x['sku']!='noodle' for x in json.loads((p/'card').read_text())['products'])
 for change in ({'active':False},{'listed':False},{'sellable':False},{'stock':0},{'units':[]}):
  write('catalog',{'items':[rb,dict(noodle,**change)]});r=replay(**opts);assert '칼국수' not in r['description'] and rice_line in r['description'][:160]
 write('catalog',{'items':[rb]});assert '칼국수' not in replay(**opts)['description']
 write('catalog',{'items':mixed});r=replay(**dict(opts,ledger_fixture=[]));assert noodle_line in r['description'][:160] and r['forum']=='skipped: no verified median'
 write('state',{'ts':99999});r=run(dict(a,**opts,holds_refresh_fixture={'n1':{'until':100180}}),kit);assert r['forum']=='skipped: cooldown' and '칼국수' not in r['description'] and rice_line in r['description'][:160]
 r=replay(**dict(opts,inventory_refresh_fixture={'units':live[:-1]+[dict(nu,expires_at=110801)]}));assert noodle_line in r['description'][:160]
 (p/'card').write_text('not json');r=run(dict(a,now=102135),kit);assert not r['ok'] and not r['card_saved'] and (p/'card').read_text()=='not json'
 return True
