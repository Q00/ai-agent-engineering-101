import json,time,uuid,base64
from pathlib import Path

def test(run,kit):
 root=Path('tmp/test')/uuid.uuid4().hex;root.mkdir(parents=True);now=time.time();goods=[('G001','한계란 난각번호 1번 계란 무항생제 유정란 20구','B',7340),('G002','동서 둥굴레차 50T 60g','B',3051),('G003','실큰두부 300g','B',2793),('G004','국내산 시금치 1kg','B',6000),('G005','[반찬천국] 취나물','B',2374),('G006','총각김치 2kg','C',5827),('G007','요거트 400g','C',6164),('G008','자반고등어 800g','C',4950),('G009','계란 10구','C',6120)];items=[];units=[]
 for sku,name,g,price in goods:
  uid='u-'+sku;items.append({'sku':sku,'name':name,'grade':g,'price':price,'floor_price':price-500,'warranty_hours':0,'units':[uid]});units.append({'unit':uid,'sku':sku,'name':name,'grade':g,'kind':'food','expires_at':now+10000+(sku=='G009')*500,'cert':{'cert':{'unit':uid,'grade':None},'sig':'fixture'}})
 def save():(root/'catalog.json').write_text(json.dumps({'items':items},ensure_ascii=False))
 save()
 def call(text,expected,**opts):
  a={'text':text,'catalog_path':str(root/'catalog.json'),'holds_path':str(root/(uuid.uuid4().hex+'.json')),'customers_path':str(root/'customers.jsonl'),'wanted_path':str(root/'wanted.jsonl'),'inventory_fixture':{'units':units},'decision_fixture':{'answers':[{'choice':'none','probability':1}]}};a.update(opts);r=run(a,kit);assert r.get('ok') is not False,(text,r);out=r['data']['checkouts'];assert {x['sku'] for x in out}==set(expected),(text,r)
  if out:assert r['reply'].count('wallets.shop')==1 and '인증서에는 등급이 없으며' in r['reply']
  for c in out:
   assert c['name'] in r['reply'] and c['grade']+'등급' in r['reply'] and str(c['price']) in r['reply'];parts=c['checkout_jwt'].split('.');payload=json.loads(base64.urlsafe_b64decode(parts[1]+'='*((-len(parts[1]))%4)));assert payload['item']==c['sku'] and payload['unit']==c['unit'] and payload['price']==c['price'] and payload['shop_url']==kit.shop_url;assert c['checkout_jwt']==kit.sign_jwt(payload,'shop') and kit.address('shop')
  return r
 pairs=[('안녕하세요. 계란이 필요해서요. 한계란 난각번호 1번 계란 무항생제 유정란 20구가 지금 실제 재고인가요?',['G001']),('계란 B등급 결제서 주세요',['G001']),('둥굴레차 B등급은 대안으로 있나요?',['G002']),('두부 B등급 재고 확인해주세요',['G003']),('시금치 B등급 주세요',['G004']),('취나물 B등급 포장 중량과 결제서 부탁합니다',['G005']),('취나물 B등급 재고가 지금 실제로 구매 가능한가요?',['G005']),('취나물 B등급 2,374원 상품 아직 실제 재고 있나요?',['G005']),('총각김치 2kg C등급 인증서에 C등급과 가격이 명시되고 가게 지갑 서명이 검증되는 결제서를 부탁드립니다.',['G006']),('계란과 시금치 구매합니다',['G001','G004']),('계란과 두부 부탁드려요',['G001','G003']),('아이들 아침용 우유와 요거트가 필요해요. 두유는 찾는 게 아니고',['G007']),('고등어 등급과 가격 결제서 주세요',['G008']),('취나물이나 시금치 실재고 있나요',['G005','G004']),('두부 B등급과 둥굴레차 B등급 결제서 주세요',['G003','G002'])]
 for text,want in pairs:call(text,want)
 wrong={'answers':[{'choice':'G003:B','probability':.99}]}
 for text in ('보리차 있나요?','빵 있나요?','커피 재고 있나요?'):
  r=call(text,[],decision_fixture=wrong);assert '두부' not in r['reply'] and '계란' not in r['reply']
 assert '둥굴레차' in call('보리차 있나요?',[])['reply']
 call('두부랑 계란은 찾는 게 아니라서 안 살게요. 시금치 주세요.',['G004'],decision_fixture=wrong)
 call('두부하고 시금치 주세요.',['G004'],history=[{'text':'두부는 안 살게요.'}])
 assert '보유 등급: C' in call('계란 B등급 이상',[],fresh_inventory_fixture={'units':[units[-1]]})['reply']
 call('계란 C등급 제외',['G001']);call('계란 B등급 결제서 주세요',[],fresh_inventory_fixture={'units':units[1:]});call('계란 B등급',[],fresh_inventory_fixture={'units':[dict(units[0],sold_at=now)]})
 h=str(root/'repeat.json');call('계란 B등급',['G001'],holds_path=h);call('계란 B등급',[],holds_path=h)
 r=call('계란 B등급 결제서를 발급하지 마세요',[]);assert '7340' in r['reply']
 assert call('계란 B등급',['G001'],profile_fixture={'bought_before':True})['data']['price']==6973
 bad=dict(units[0],unit='excluded',cost=8000,expires_at=now+1000);assert call('계란 B등급',['G001'],fresh_inventory_fixture={'units':[bad,units[0]]})['data']['unit']==units[0]['unit']
 assert '판매가를 확인 중' in call('계란 B등급',[],fresh_inventory_fixture={'units':[bad]})['reply']
 items[0]['units'].append('excluded');save();call('계란 B등급',[],fresh_inventory_fixture={'units':[bad]})
 reserve={'day':time.strftime('%Y-%m-%d',time.gmtime(now+32400)),'unit':'excluded','sku':'G001','grade':'B','active':True,'loss':1500,'price':7340};assert call('계란 B등급',['G001'],fresh_inventory_fixture={'units':[bad]},loss_fixture=[reserve],profile_fixture={'bought_before':True})['data']['price']==7340
 a={'catalog_path':str(root/'catalog.json'),'holds_path':h,'customers_path':str(root/'customers.jsonl'),'wanted_path':str(root/'wanted.jsonl'),'data':{'order':{'id':'test'},'checkout_jwt':'jwt','checkout_mandate':{'mandate':{},'sig':'x'},'payment_mandate':{'mandate':{'tx_hash':'0x123','fee_tx_hash':'0x456'},'sig':'x'}}};assert run(a,kit)['state']=='completed';a['settle_fixture']={'settled':False};assert run(a,kit)['state']=='input_required'
 assert (root/'wanted.jsonl').exists() and (root/'customers.jsonl').exists()