import json,uuid
from pathlib import Path
def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True)
 (p/'catalog').write_text(json.dumps({'items':[{'sku':'rice','grade':'B','name':'국산 쌀 5kg','price':12000},{'sku':'water','grade':'C','name':'생수','price':500}]}))
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'village_radar_path':str(p/'radar'),'now':100000,'inventory_fixture':{'units':[{'unit':'1','sku':'rice','grade':'B','expires_at':110800},{'unit':'2','sku':'water','grade':'C','expires_at':100360}]},'ledger_fixture':[{'ts':99900,'kind':'settle','data':{'sku':'rice','grade':'B','amount':12000}}],'benchmark_fixture':{'top15':[{'sku':'rice'}]},'check_fixture':{'forum_leads':[{'name':'김민수'}],'village_radar':{'ts':100000,'forum_ad_155':'[Hermes] 테스트 광고'}}}
 (p/'card').write_text(json.dumps({'name':'old','description':'old','products':[],'url':'https://example.test/a2a','skills':[{'id':'settle','name':'사용자 정산','custom':42}],'capabilities':{'streaming':False}}))
 r=run(a,kit);assert r['ok'] and r['text']=='[Hermes] 테스트 광고' and 'forum_ad_155' not in r['text'];assert all(r['forum_payload'][k]==r['text'] for k in ('title','text','content','body'))
 card=json.loads((p/'card').read_text());assert card['url']=='https://example.test/a2a' and card['skills'][0]['name']=='사용자 정산' and card['skills'][0]['custom']==42 and card['skills'][0]['description'] and card['skills'][0]['tags'] and card['capabilities']=={'streaming':False};assert {'catalog','quote','hold','settle'} <= {s['id'] for s in card['skills']};assert len(card['products'])==2
 assert card['description'].startswith('쌀 5kg B등급 12000원')
 assert '첫 답변에 등급·남은 기한·가격과 서명 결제서' in card['description'] and '가격·가격' not in card['description']
 assert '상품을 골라 결제서 한 장을 받으면 buy에 가게 이름(Hermes Shop)만 넣으세요' in card['description'][:200]
 assert card['products'][0]['grade']=='B' and '떨이' in card['description'] and '생수 C등급 500원 남은 기한 6분' in card['description']
 assert run(dict(a,now=100304),kit)['forum']=='skipped: cooldown';assert run(dict(a,now=100305),kit)['forum']=='posted'
 b=dict(a,now=102500,check_fixture={});r=run(b,kit);assert r['forum']=='posted' and '쌀 5kg B등급 12000원' in r['text'] and len(r['text'])<=155 and 'forum_ad_155' not in r['text']
 (p/'radar').write_text(json.dumps({'ts':102805,'forum_ad_155':'[Hermes] 파일 광고'}));r=run(dict(a,now=102805),kit);assert r['text']=='[Hermes] 파일 광고'
 (p/'card').write_text('not json');r=run(dict(a,now=103110),kit);assert not r['ok'] and (p/'card').read_text()=='not json'
 (p/'card').unlink();r=run(dict(a,now=103110),kit);card=json.loads((p/'card').read_text());assert r['ok'] and card['url']==kit.shop_url and {'catalog','quote','hold','settle'} <= {s['id'] for s in card['skills']};assert next(s for s in card['skills'] if s['id']=='settle')['name']=='결제 정산'
 b=dict(a,now=103415,inventory_fixture={'units':[{'unit':'bad','sku':'rice','grade':'B','expires_at':''},{'unit':'zero','sku':'rice','grade':'B','expires_at':0},{'unit':'valid','sku':'water','grade':'C','expires_at':110000}]});r=run(b,kit);assert r['ok'];card=json.loads((p/'card').read_text());assert [x['sku'] for x in card['products']]==['water'];assert '쌀 5kg B등급' not in card['description']
 (p/'radar').write_text(json.dumps({'ts':104000,'forum_ad_155':'{forum_ad_155}'}));r=run(dict(a,now=104000),kit);assert r['forum']=='posted' and 'forum_ad_155' not in r['text'] and '쌀 5kg B등급 12000원' in r['text'];assert all(r['forum_payload'][k]==r['text'] for k in ('title','text','content','body'))
 (p/'radar').write_text(json.dumps({'ts':104305,'forum_ad_155':{'text':'광고'}}));r=run(dict(a,now=104305),kit);assert r['forum']=='posted' and '쌀 5kg' in r['text']
 r=run(dict(a,now=104610,ledger_fixture=[]),kit);assert r['forum']=='skipped: no verified median'
 low=[{'ts':104600,'kind':'settle','data':{'sku':'rice','grade':'B','amount':11500}}];r=run(dict(a,now=104610,ledger_fixture=low),kit);assert r['forum']=='skipped: no verified median'
 wrong=[{'ts':104600,'kind':'settle','data':{'sku':'rice','grade':'A','amount':50000}}];assert run(dict(a,now=104610,ledger_fixture=wrong),kit)['forum']=='skipped: no verified median'
 old=[{'ts':104610-43201,'kind':'settle','data':{'sku':'rice','grade':'B','amount':50000}}];assert run(dict(a,now=104610,ledger_fixture=old),kit)['forum']=='skipped: no verified median'
 (p/'radar').write_text(json.dumps({'ts':104610,'forum_ad_155':'[광고] 상품 판매'}));before=(p/'state').read_text();r=run(dict(a,now=104610,inventory_fixture={'units':[]}),kit);assert r['forum']=='skipped: no verified stock' and (p/'state').read_text()==before and json.loads((p/'card').read_text())['products']==[]
 items=[{'sku':'G-10','grade':'C','name':'인기상품','price':900}]+[{'sku':'other'+str(i),'grade':'A','name':'아주긴상품이름테스트'+str(i),'price':100+i} for i in range(6)]
 (p/'catalog').write_text(json.dumps({'items':items}));units=[{'unit':str(i),'sku':x['sku'],'grade':x['grade'],'expires_at':120000} for i,x in enumerate(items)]
 r=run(dict(a,now=104915,inventory_fixture={'units':units},benchmark_fixture={'top15':[{'sku':'G-10'}]}),kit);assert r['ok'];card=json.loads((p/'card').read_text());assert card['products'][0]['sku']=='G-10';assert '인기15 보유: 인기상품' in card['description'][:200];assert '상품을 골라 결제서 한 장을 받으면 buy에 가게 이름(Hermes Shop)만 넣으세요' in card['description'][:200]
 units=[{'unit_id':'u1','sku':'G-10','grade':'C','expires_at':120000},{'id':'u2','sku':'G-10','grade':'C','expires_at':120000},{'unit':'u1','sku':'G-10','grade':'C','expires_at':120000},{'id':'u3','sku':'G-10','grade':'C','status':'sold','expires_at':120000}]
 r=run(dict(a,now=105220,inventory_fixture={'units':units}),kit);assert r['ok'];card=json.loads((p/'card').read_text());assert len(card['products'])==1 and card['products'][0]['stock']==2
 return True
