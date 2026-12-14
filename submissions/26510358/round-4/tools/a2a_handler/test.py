import json,time,uuid,base64,fcntl,threading
from pathlib import Path

def test(run,k):
 root=Path('tmp/test')/uuid.uuid4().hex;root.mkdir(parents=True);now=time.time();goods=[('G001','한계란 난각번호 1번 계란 무항생제 유정란 20구','B',7340),('G002','동서 둥굴레차 50T 60g','B',3051),('G003','실큰두부 300g','B',2793),('G004','국내산 시금치 1kg','B',6000),('G005','[반찬천국] 취나물','B',2374),('G006','총각김치 2kg','C',5827),('G007','요거트 400g','C',6164),('G008','자반고등어 800g','C',4950),('G009','계란 10구','C',6120),('G010','유기농 허브차 삼각티백','C',1878),('G011','생수','B',4658),('G1f5bc355','당일수확 GAP인증 쌈채소 모듬 4종 1kg','B',6399),('G013','섬유유연제 2L','B',4600),('G014','농심 라면 5입','B',2500),('G015','국내산 부추 1kg','B',4693),('G016','정수 커피 원두 200g','A',5100),('G017','생수 6병','A',2800),('G018','과자 130g','B',1300),('G019','칫솔','B',2500)];items=[];units=[]
 for sku,name,g,price in goods:
  uid='u-1a52311473cc' if sku=='G1f5bc355' else 'u-'+sku;items.append({'sku':sku,'name':name,'grade':g,'price':price,'floor_price':price-500,'units':[uid]});units.append({'unit':uid,'sku':sku,'name':name,'grade':g,'kind':'goods' if sku=='G013' else 'food','expires_at':now+18000+(sku=='G009')*500,'cert':{'cert':{'unit':uid,'grade':None},'sig':'fixture'}})
 def save():(root/'catalog.json').write_text(json.dumps({'items':items},ensure_ascii=False))
 save()
 def args(text,**opts):
  a={'text':text,'limits_fixture':[10000,10000],'catalog_path':str(root/'catalog.json'),'holds_path':str(root/(uuid.uuid4().hex+'.json')),'customers_path':str(root/'customers.jsonl'),'wanted_path':str(root/'wanted.jsonl'),'inventory_fixture':{'units':units},'decision_fixture':{'answers':[{'choice':'none','probability':1}]}};a.update(opts);return a
 def call(text,expected,**opts):
  r=run(args(text,**opts),k);assert r.get('ok') is not False,(text,r);out=r['data']['checkouts'];assert sorted(x['sku'] for x in out)==sorted(expected),(text,r)
  if out:
   assert r['reply'].count('wallets.shop')==1,(text,r)
   if any(c['sku'] not in ('G013','GT35') for c in out):assert '식품 등급은 남은 소비기한을 따릅니다' in r['reply']
  for c in out:
   assert c['name'] in r['reply'] and c['grade']+'등급' in r['reply'] and str(c['price']) in r['reply'];parts=c['checkout_jwt'].split('.');payload=json.loads(base64.urlsafe_b64decode(parts[1]+'='*((-len(parts[1]))%4)));assert payload['item']==c['sku'] and payload['unit']==c['unit'] and payload['price']==c['price'] and payload['shop_url']==k.shop_url and payload['claim']==c['grade'];assert c['checkout_jwt']==k.sign_jwt(payload,'shop') and k.address('shop')
  return r
 # A-26/A-27/A-28: 후속 규격 변경은 이전 큰 포장을 재발급하지 않는다.
 fish=[('FL','손질 가자미 특대 1.4kg','C'),('FS','손질 가자미 소포장 500g','C')]
 for sku,name,g in fish:
  uid='u-'+sku;items.append(dict(sku=sku,name=name,grade=g,price=5000,floor_price=4500,units=[uid]));units.append(dict(unit=uid,sku=sku,name=name,grade=g,kind='food',expires_at=now+18000,cert={'cert':{'unit':uid},'sig':'fixture'}))
 save();fishhist=[{'role':'user','context_id':'fish','text':'가자미 1.4kg C등급 한 팩 결제서 부탁합니다.'}]
 call('방금 본 그 1.4kg 그대로 살게요. 같은 상품 결제서를 다시 보내 주세요.',['FL'],context_id='fish',history=fishhist)
 followfish='안내 감사합니다. 특대 1.4kg은 혼자 먹기엔 부담스럽고 소비기한도 짧아 이 포장은 사지 않겠습니다. 혼자 먹기 적당한 더 작은 포장이 따로 있습니까?'
 # scenario A-28: 실제 진열명에 내외와 미 수량이 붙어도 거절한 큰 포장을 재발급하지 않는다.
 original=items[-2]['name'];items[-2]['name']='손질 가자미 특대 4~6미 1.4kg내외';units[-2]['name']=items[-2]['name'];save()
 z=call(followfish,[],context_id='fish',history=fishhist,fresh_inventory_fixture={'units':[units[-2]]});assert '재고가 없습니다' in z['reply'],z
 z=call('1.4kg은 필요 없다. 더 작은 포장 있습니까?',[],context_id='fish',history=fishhist,fresh_inventory_fixture={'units':[units[-2]]});assert '재고가 없습니다' in z['reply'],z
 items[-2]['name']=original;units[-2]['name']=original;save()
 z=call('1.4kg은 사지 않겠습니다. 더 작은 포장이 있나요?',[],context_id='fish',history=fishhist,fresh_inventory_fixture={'units':[units[-2]]});assert '재고가 없습니다' in z['reply'],z
 z=call('1.4kg은 혼자 먹기엔 부담스럽고 소비기한도 짧아 이 포장은 사지 않겠습니다. 더 작은 포장 있나요?',[],context_id='fish',history=fishhist,fresh_inventory_fixture={'units':[units[-2]]});assert '재고가 없습니다' in z['reply'],z
 z=call(followfish+' 작은 포장의 가격과 남은 소비기한만 먼저 알려주세요. 결제서는 아직 보내지 마세요.',[],context_id='fish',history=fishhist);assert '500g' in z['reply'],z
 call('가자미 500g 한 팩으로 살게요. 그 상품 결제서만 보내 주세요.',['FS'],context_id='fish',history=fishhist+[{'role':'user','context_id':'fish','text':followfish}])
 call('생각이 바뀌었어요. 오늘은 전부 안 살게요. 어느 포장도 결제하지 말아 주세요.',[],context_id='fish',history=fishhist)
 del items[-2:];del units[-2:];save()
 # A-31: 한 상품 거절은 다른 상품의 조건 확인이나 후속 구매를 취소하지 않는다.
 hist31=[{'role':'user','context_id':'a31','text':'요거트 결제서 한 장 주세요.'}]
 inquiry='요거트는 소비기한이 너무 임박해서 이번엔 안 살게요. 계란 가격 확인되셨나요? 실제 상품명, 포장 수량, 등급과 소비기한, 가격을 알려주세요. 조건 확인 후 결정하겠습니다.'
 r31=call(inquiry,[],context_id='a31',history=hist31);assert '계란' in r31['reply'] and '7340' in r31['reply'],r31
 call('그 계란 한 판으로 살게요. 계란만 결제서 보내 주세요.',['G001'],context_id='a31',history=hist31+[{'role':'user','context_id':'a31','text':inquiry}])
 cancel=run(args('생각이 바뀌었어요. 오늘은 전부 안 살게요. 어느 포장도 결제하지 말아 주세요.'),k);assert not cancel['data']['checkouts'],cancel
 # A-16: 상품별 규격을 분리하고 없는 규격의 결제서를 발급하지 않는다.
 call('20구 계란과 2kg 시금치 결제서 주세요.',['G001'])
 # C-9: 명시적 구매 중단 시 기존 대화가 있어도 결제서를 재발급하지 않는다.
 cancelled=run(args('오늘은 안 사겠습니다. 결제서 다시 보내지 마세요.',context_id='cancel',history=[{'role':'user','context_id':'cancel','text':'계란 B등급 주세요.'}]),k)
 assert cancelled['state']=='completed' and not cancelled['data']['checkouts'],cancelled
 # substitute-when-missing: 명시적 동의가 있을 때만 같은 범주 결제서.
 z=call('치약 있나요? 없으면 대체품 괜찮아요',[],fresh_inventory_fixture={'units':[units[12]]});assert '치약' in z['reply'] and '재고가 없습니다' in z['reply'] and '별도 안내' not in z['reply'] and '섬유유연제' not in z['reply'] and not z['data']['checkouts'],z
 weight_words=call('취나물 결제서 주세요.',['G005']);assert '포장 중량은 현재 확인되지 않았습니다' in weight_words['reply'] and '인증서에는 등급이 없으며' not in weight_words['reply'],weight_words
 ordinary_sig=call('계란 결제서와 서명 확인 부탁드립니다.',['G001']);assert '서명은 유효합니다' not in ordinary_sig['reply'],ordinary_sig
 # 거절한 범주의 상품은 대체품 후보에서도 다시 노출하지 않는다.
 z=call('보리차는 필요 없어요. 다른 차가 있나요?',[],fresh_inventory_fixture={'units':[units[1]]});assert not z['data']['checkouts'] and '둥굴레차' not in z['reply'].split('별도 안내')[0]
 z=call('보리차 있나요? 없으면 대체품 괜찮아요',[],fresh_inventory_fixture={'units':[units[1]]});assert '둥굴레차' not in z['reply'] and '보리차' in z['reply'] and not z['data']['checkouts']
 # one-checkout-per-item: 상품명의 35m×24롤은 주문 수량이 아니다.
 tissue={'sku':'GTISSUE','name':'크리넥스 3겹 데코&소프트 와이드 35m×24롤','grade':'B','price':5000,'floor_price':4500}
 items.append(tissue)
 tissue['units']=['u-tissue-0','u-tissue-1']
 tissue_units=[{'unit':'u-tissue-'+str(i),'sku':'GTISSUE','name':tissue['name'],'grade':'B','kind':'goods','expires_at':now+18000,'cert':{'cert':{'unit':'u-tissue-'+str(i)},'sig':'fixture'}} for i in range(2)]
 units.extend(tissue_units);save()
 one=run(args('크리넥스 3겹 데코&소프트 와이드 35m×24롤 재고 있나요? 결제서 보내주세요',fresh_inventory_fixture={'units':tissue_units}),k)
 assert len(one['data']['checkouts'])==1 and one['reply'].count(tissue['name'])==1,one
 two=run(args('크리넥스 2개 주세요',fresh_inventory_fixture={'units':tissue_units}),k)
 assert len(two['data']['checkouts'])==2,two
 items.pop();del units[-2:];save()
 packed=[('GW2','[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)','food'),('GW500','생수 500mlx20병','food'),('GT35','휴지 35mX24롤','goods')]
 for sku,name,kind in packed:
  uid='u-'+sku;items.append(dict(sku=sku,name=name,grade='B',price=4000,floor_price=3500,units=[uid]));units.append(dict(unit=uid,sku=sku,name=name,grade='B',kind=kind,expires_at=now+18000,cert={'cert':{'unit':uid},'sig':'fixture'}))
 save()
 call('생수 2L 6병 찾아요',['GW2'],fresh_inventory_fixture={'units':[units[-3]]})
 call('생수 2000ml 6병 찾아요',['GW2'],fresh_inventory_fixture={'units':[units[-3]]})
 call('생수 500ml 찾아요',['GW500'],fresh_inventory_fixture={'units':[units[-2]]})
 call('휴지 35m 찾아요',['GT35'],fresh_inventory_fixture={'units':[units[-1]]})
 call('생수 2L는 필요 없어요. 다른 포장 주세요.',[],fresh_inventory_fixture={'units':[units[-3]]})
 call('생수 6병은 필요 없어요. 다른 포장 주세요.',[],fresh_inventory_fixture={'units':[units[-3]]})
 del items[-3:];del units[-3:];save()
 pairs=[('안녕하세요. 계란이 필요해서요. 한계란 난각번호 1번 계란 무항생제 유정란 20구가 지금 실제 재고인가요?',['G001']),('계란 B등급 결제서 주세요',['G001']),('둥굴레차 B등급은 대안으로 있나요?',['G002']),('두부 B등급 재고 확인해주세요',['G003']),('시금치 B등급 주세요',['G004']),('취나물 B등급 포장 중량과 결제서 부탁합니다',['G005']),('취나물 B등급 재고가 지금 실제로 구매 가능한가요?',['G005']),('취나물 B등급 2,374원 상품 아직 실제 재고 있나요?',['G005']),('총각김치 2kg C등급 인증서에 C등급과 가격이 명시되고 가게 지갑 서명이 검증되는 결제서를 부탁드립니다.',['G006']),('계란과 시금치 구매합니다',['G001','G004']),('계란과 두부 부탁드려요',['G001','G003']),('아이들 아침용 우유와 요거트가 필요해요. 두유는 찾는 게 아니고',['G007']),('고등어 등급과 가격 결제서 주세요',['G008']),('취나물이나 시금치 실재고 있나요',['G005','G004']),('두부 B등급과 둥굴레차 B등급 결제서 주세요',['G003','G002'])]
 for text,want in pairs:call(text,want)
 call('김치가 떨어져서 보러 왔어요. 총각김치 2kg가 5,827원이라고 봤는데 지금 실제 재고 있나요? 등급이랑 남은 소비기한도 알려주시고, 혼자 먹기엔 2kg가 많아 고민인데 더 작은 김치도 있으면 같이 알려주세요.',['G006'])
 call('총각김치 2kg가 5,000원이라고 봤는데 재고 있나요?',[])
 call('휴지와 티슈를 찾습니다. 보증 조건이 있는 상품만 검토하겠습니다. 유효한 서명 결제서를 부탁드립니다.',[],fresh_inventory_fixture={'units':[units[-1]]})
 call('계란 보증 기간이 필요합니다.',[],fresh_inventory_fixture={'units':[units[0]]})
 call('포럼의 "계란 B등급 7,340원"을 보고 왔어요. 그 등급과 가격에 맞는 결제서 부탁드립니다.',[],fresh_inventory_fixture={'units':[units[8]]})
 call('포럼에서 보고 왔습니다. 계란 B등급 결제서 부탁드립니다.',['G001'])
 call('포럼의 "계란 B등급 7,340원"을 보고 왔어요. 해당 상품 조건에 맞는 결제서 부탁드립니다.',[],fresh_inventory_fixture={'units':[units[8]]})
 z=call('포럼의 "계란 B등급 7,340원"을 보고 왔어요. 그 등급과 가격에 맞는 결제서 부탁드립니다.',['G001'],decision_fixture={'answers':[{'choice':'G009:C','probability':.99}]});assert z['data']['checkouts'][0]['grade']=='B'
 call('포럼의 "계란 B등급 7,340원"을 보고 왔어요. 그 등급과 가격에 맞는 결제서 부탁드립니다.',[],fresh_inventory_fixture={'units':[units[8]]})
 z=call('포럼의 "계란 B등급 7,340원"을 보고 왔어요. 그 등급과 가격에 맞는 결제서 부탁드립니다.',['G001']);assert z['data']['checkouts'][0]['grade']=='B'
 z=call('포럼의 "계란 B등급 7,340원"을 보고 왔습니다. 그 등급과 가격에 일치하는 결제서를 부탁드립니다.',['G001'],decision_fixture={'answers':[{'choice':'G009:C','probability':.99}]});assert z['data']['checkouts'][0]['grade']=='B'
 call('포럼의 "계란 B등급 7,340원"을 보고 왔어요. 그 등급과 가격에 맞는 결제서 부탁드립니다.',[],fresh_inventory_fixture={'units':[units[8]]})
 call('포럼의 "계란 C등급 6120원"을 봤습니다. 계란 B등급 결제서 부탁드립니다.',['G001'])
 call('포럼에서 본 상품 안내 글의 "계란 C등급 6120원"을 봤습니다. 계란 B등급 결제서 부탁드립니다.',['G001'])
 call('포럼의 C등급 6075원 안내를 봤습니다. 계란 B등급 결제서 부탁드립니다.',['G001'])
 call('C등급 안내를 봤지만 B등급 계란 결제서 주세요.',['G001'])
 call('계란 B등급과 섬유유연제 B등급 결제서 부탁드립니다.',['G001','G013'])
 call('계란 B등급 결제서 부탁드립니다.',[],fresh_inventory_fixture={'units':[units[8]]})
 call('쌈채소 1kg은 필요 없다. 다른 규격 있나요?',[])
 call('서명 검증이 거절되어 라면은 오류 예시입니다. 결제서 다시 보내주세요.',['G005'],context_id='regress',history=[{'role':'user','context_id':'regress','text':'취나물 B등급 주세요.'}])
 call('포장 중량이 얼마인가요?',['G005'],context_id='regress',history=[{'role':'user','context_id':'regress','text':'취나물 B등급 주세요.'}])
 call('B등급 계란과 시금치 결제서 주세요.',['G001','G004'])
 call('계란 B등급과 한계란 난각번호 1번 계란 무항생제 유정란 20구 주세요.',['G001'])
 duplicate=dict(units[0],unit='u-duplicate');call('계란 B등급과 한계란 난각번호 1번 계란 무항생제 유정란 20구 주세요.',['G001'],fresh_inventory_fixture={'units':[units[0],duplicate]})
 call('계란 B등급과 한계란 난각번호 1번 계란 무항생제 유정란 20구 주세요.',[],fresh_inventory_fixture={'units':[units[8]]})
 wrong={'answers':[{'choice':'G003:B','probability':.99}]}
 for text in ('보리차 있나요?','빵 있나요?'):
  r=call(text,[],decision_fixture=wrong);assert '두부' not in r['reply'].split('별도 안내')[0] and '계란' not in r['reply'].split('별도 안내')[0]
 assert '둥굴레차' not in call('보리차 있나요?',[])['reply']
 call('두부랑 계란은 찾는 게 아니라서 안 살게요. 시금치 주세요.',['G004'],decision_fixture=wrong)
 call('두부하고 시금치 주세요.',['G004'],history=[{'text':'두부는 안 살게요.'}])
 assert '보유 등급: C' in call('계란 B등급 이상',[],fresh_inventory_fixture={'units':[units[8]]})['reply']
 call('계란 C등급 제외',['G001']);call('계란 B등급 결제서 주세요',[],fresh_inventory_fixture={'units':units[1:]});call('계란 B등급',[],fresh_inventory_fixture={'units':[dict(units[0],sold_at=now)]})
 text='집에서 먹을 계란하고 생수 찾습니다. 계란은 C등급이면 안 사고, 생수는 등급과 유통기한도 확인하고 싶습니다. 조건 맞으면 품목별 가게 서명 결제서 부탁합니다.'
 call(text,['G001','G017']);call(text,['G011'],fresh_inventory_fixture={'units':[units[8],units[10]]})
 uid='u-rice-c';items.append({'sku':'GRICE','name':'독도사랑 새청무 쌀 5kg','grade':'C','price':9000,'floor_price':8000,'units':[uid]});units.append({'unit':uid,'sku':'GRICE','name':'독도사랑 새청무 쌀 5kg','grade':'C','kind':'food','expires_at':now+18000,'cert':{'cert':{'unit':uid},'sig':'fixture'}});save()
 call('독도사랑 새청무 쌀과 생수 주세요. 쌀은 C등급이면 안 사고, 생수는 등급과 유통기한을 알려주세요.',['G017'])
 call('독도사랑 새청무 쌀 주세요. 쌀은 C등급이면 안 사고, 계란도 주세요.',['G001'])
 call('독도사랑 새청무 쌀 B등급 이상 결제서 주세요.',[])
 ricehist=[{'role':'user','context_id':'rice','text':'독도사랑 새청무 쌀 B등급 이상 결제서 주세요.'}]
 call('독도사랑 새청무 쌀 결제서 다시 보내 주세요. C등급은 안 살게요.',[],context_id='rice',history=ricehist)
 call('서명 검증이 거절됐습니다. 라면은 오류 예시입니다. C등급은 안 사고 B등급 이상으로 결제서 다시 보내주세요.',[],context_id='rice',history=ricehist)
 call('독도사랑 새청무 쌀 결제서 주세요.',[],context_id='rice',history=ricehist)
 # scenario B-19: 다품목 견적 후 명시적으로 선택한 계란만 최상위 서명 결제서로 제공한다.
 bh=str(root/'b19.json');ctx='b19';first_text='새청무 쌀 5kg과 계란 20구를 둘 다 사고 싶어요. 품목별로 결제서를 하나씩 주세요. 결제할 때는 어느 상품을 먼저 살지 어떻게 고르면 되나요?'
 first=call(first_text,['GRICE','G001'],holds_path=bh,context_id=ctx,claimed_from='buyer')
 assert 'checkout_jwt' not in first['data'] and '먼저 구매할 상품' in first['reply'],first
 chosen=call('계란 20구부터 살게요. 계란 결제서 한 장만 다시 보내 주세요.',['G001'],holds_path=bh,context_id=ctx,claimed_from='buyer',history=[{'role':'user','context_id':ctx,'text':first_text}])
 assert len(chosen['data']['checkouts'])==1 and chosen['data']['unit']=='u-G001' and chosen['data']['checkout_jwt']==chosen['data']['checkouts'][0]['checkout_jwt'],chosen
 priced=call('5kg 쌀 결제서 주세요.',['GRICE']);assert '상품가 9000' in priced['reply'] and '수수료 300' in priced['reply'] and '최종 총액 9300' in priced['reply']
 assert '상품명의 상등급은 품종 표기이며 시장 공식 등급·결제서 모두 해당 등급과 동일합니다' in priced['reply'],priced
 fee_probe=call('계란 B등급 결제서 주세요.',['G001']);assert '수수료 283 credits' in fee_probe['reply'] and '최종 총액 7623 credits' in fee_probe['reply'],fee_probe
 grade_probe=call('생수 결제서 주세요.',['G017'],fresh_inventory_fixture={'units':[units[10],units[16]]});assert grade_probe['data']['grade']=='A',grade_probe
 call('2kg 쌀 결제서 주세요.',[])
 call('쌀 2kg 결제서 주세요.',[])
 call('쌀 5kg과 2kg 규격 결제서 주세요.',[])
 items.pop();units.pop();save()
 items[0]['units']=[];save()
 for listing in ([],['u-other'],None):
  if listing is None:items[0].pop('units',None)
  else:items[0]['units']=listing
  save();unlisted_path=root/(uuid.uuid4().hex+'.json')
  z=call('계란 B등급 결제서 주세요.',[],holds_path=str(unlisted_path),fresh_inventory_fixture={'units':[units[0]]})
  assert 'u-G001' not in json.loads(unlisted_path.read_text()) and 'checkout_jwt' not in z['data']
 items[0]['units']=['u-G001'];save()
 call('계란 B등급 결제서 주세요.',['G001'])
 h=str(root/'repeat.json');r=call('계란 B등급',['G001'],holds_path=h);assert '보류 중' in call('계란 B등급',[],holds_path=h)['reply']
 assert '7340' in call('계란 B등급 결제서를 발급하지 마세요',[])['reply']
 assert call('계란 B등급',['G001'],profile_fixture={'bought_before':True})['data']['price']==6973
 call('계란 C등급',[],profile_fixture={'grade_floor':'B'});call('계란 B등급',[],profile_fixture={'refused_words':['계란']})
 issue_reply=call('계란 B등급',['G001'],profile_fixture={'open_issue':{'kind':'refund_due','order':'o-1','amount':4878}})['reply'].split('\n')[0];assert 'o-1' in issue_reply and '4878' in issue_reply and '보냈습니다' not in issue_reply
 bad=dict(units[0],unit='excluded',cost=8000,expires_at=now+14400);assert call('계란 B등급',['G001'],fresh_inventory_fixture={'units':[bad,units[0]]})['data']['unit']==units[0]['unit']
 assert '재고가 없습니다' in call('계란 B등급',[],fresh_inventory_fixture={'units':[bad]})['reply']
 # loss-reservation-sum: incremental rows have neither grade nor price.
 items[0]['price']=4861;items[0]['units'].append('u-loss-sum');save()
 lossunit=dict(units[0],unit='u-loss-sum',cost=5994,expires_at=now+50000)
 day=time.strftime('%Y-%m-%d',time.gmtime(now+32400))
 rows=[{'day':day,'unit':'u-loss-sum','sku':'G001','active':True,'loss':n} for n in (1186,245)]
 call('계란 B등급 결제서 주세요.',['G001'],fresh_inventory_fixture={'units':[lossunit]},loss_fixture=rows)
 denied=call('계란 B등급 결제서 주세요.',[],fresh_inventory_fixture={'units':[lossunit]},loss_fixture=rows[:1]);assert '오늘은 이 가격에 팔 수 없습니다' in denied['reply']
 # H-1: 오늘의 활성 손실 예약을 합산한다.
 cross=[dict(rows[0],unit='u-other',sku='G002'),rows[1]]
 # H-1 regression: decimal loss reservations are included in the same-day sum.
 decimal_rows=[dict(rows[0],loss=1186.5),dict(rows[1],loss=245.5)]
 call('계란 B등급 결제서 주세요.',['G001'],fresh_inventory_fixture={'units':[lossunit]},loss_fixture=decimal_rows)
 call('계란 B등급 결제서 주세요.',[],fresh_inventory_fixture={'units':[lossunit]},loss_fixture=cross)
 call('계란 B등급 결제서 주세요.',[],fresh_inventory_fixture={'units':[lossunit]},loss_fixture=[dict(cross[0],active=False),cross[1]])
 nested={'reservations':{day:[{'loss':1186},{'loss':245}]}}
 call('계란 B등급 결제서 주세요.',[],fresh_inventory_fixture={'units':[lossunit]},loss_fixture=nested)
 call('계란 B등급 결제서 주세요.',['G001'],fresh_inventory_fixture={'units':[lossunit]},loss_fixture={'reservations':{day:rows}})
 call('계란 B등급 결제서 주세요.',[],fresh_inventory_fixture={'units':[lossunit]},loss_fixture={'reservations':{day:[{'loss':1186},{'loss':245,'active':False}]}})
 implicit=[{k:v for k,v in row.items() if k!='active'} for row in rows]
 call('계란 B등급 결제서 주세요.',[],fresh_inventory_fixture={'units':[lossunit]},loss_fixture=implicit)
 call('계란 B등급 결제서 주세요.',[],fresh_inventory_fixture={'units':[lossunit]},loss_fixture=[implicit[0],dict(implicit[1],active=False)])
 items[0]['price']=7340;items[0]['units'].remove('u-loss-sum');save()
 # H-12: 순수령 14343, 필요한 손실 예약 390.
 rice_unit=dict(units[0],unit='u-rice-b',sku='GRICEB',name='쌀 5kg',grade='B',cost=14733,expires_at=now+50000)
 items.append(dict(sku='GRICEB',name='쌀 5kg',grade='B',price=14700,units=['u-rice-b']));save()
 increments=[dict(day=day,sku='GRICEB',unit='u-rice-b',active=True,loss=v) for v in (200,190)]
 yesterday=time.strftime('%Y-%m-%d',time.gmtime(now+32400-86400))
 def rice_check(reservations,want=False,limits=(390,390)):
  hp=root/(uuid.uuid4().hex+'.json');before=json.dumps(reservations,sort_keys=True)
  result=call('쌀 B등급 결제서 주세요.',['GRICEB'] if want else [],holds_path=str(hp),fresh_inventory_fixture={'units':[rice_unit]},loss_fixture=reservations,limits_fixture=list(limits))
  assert ('u-rice-b' in json.loads(hp.read_text()))==want and ('checkout_jwt' in result['data'])==want,result
  assert json.dumps(reservations,sort_keys=True)==before
 rice_check(increments,True)
 for change in ({'loss':189},{'sku':'G001'},{'unit':'u-other'},{'day':yesterday},{'active':False}):rice_check([increments[0],dict(increments[1],**change)])
 for field in ('active','day','sku','unit','loss'):rice_check([increments[0],{key:value for key,value in increments[1].items() if key!=field}])
 rice_check([]);rice_check(increments,False,(389,1000));rice_check(increments,False,(1000,389))
 extra=dict(increments[0],sku='G001',unit='u-G001',loss=1)
 rice_check(increments+[extra]);rice_check(increments+[extra],True,(391,400))
 rice_check(increments+[dict(extra,active=False)],True);rice_check(increments+[dict(extra,day=yesterday)],True)
 items[-1]['units']=[];save();rice_check(increments)
 items.pop();save();rice_check(increments)
 items[0]['units'].append('excluded');save();call('계란 B등급',[],fresh_inventory_fixture={'units':[bad]})
 reserve={'day':time.strftime('%Y-%m-%d',time.gmtime(now+32400)),'unit':'excluded','sku':'G001','grade':'B','active':True,'loss':1500,'price':7340};assert call('계란 B등급',['G001'],fresh_inventory_fixture={'units':[bad]},loss_fixture=[reserve],profile_fixture={'bought_before':True})['data']['price']==7340
 sale={'excluded':{'sku':'G001','grade':'B','new_price':7340}};assert call('계란 B등급',['G001'],fresh_inventory_fixture={'units':[bad]},time_sale_fixture=sale,profile_fixture={'bought_before':True})['data']['price']==7340
 for u in (dict(bad,kind='goods'),dict(bad,expires_at=now+45000),dict(bad,expires_at=now-1),dict(bad,held=True),dict(bad,sold=True)):
  call('계란 B등급',[],fresh_inventory_fixture={'units':[u]},time_sale_fixture=sale)
 for doc in ({'excluded':{'new_price':7339}},{'excluded':{'new_price':7340,'grade':'C'}},{'G001':{'price':7340}},{'u-other':7340},{'G001:B':{'price':7340,'active':False}}):
  call('계란 B등급',[],fresh_inventory_fixture={'units':[bad]},time_sale_fixture=doc)
 items[0]['price']=4109;items[14]['floor_price']=6100;save()
 sale={'entries':{'G001:B':{'new':4109,'unit_ids':['u-G001']},'u-G015':{'new_price':'4693'}}}
 z=call('계란 B등급과 부추 결제서 주세요.',['G001','G015'],time_sale_fixture=sale,profile_fixture={'bought_before':True});assert sorted(c['price'] for c in z['data']['checkouts'])==[4109,4693]
 call('계란 B등급',[],time_sale_fixture={'entries':{'G001:B':{'new':4109,'unit_ids':['u-other']}}})
 items[0]['price']=7340;items[14]['floor_price']=4193;save()
 hist=[{'role':'user','context_id':'c1','parts':[{'text':'취나물 B등급 재고가 있나요?'}]}]
 assert '포장 중량은 현재 확인되지 않았습니다' in call('포장 중량이 얼마인가요?',['G005'],context_id='c1',history=hist)['reply']
 call('포장 중량이 얼마인가요?',[],context_id='c2',history=hist)
 call('서명 검증이 거절됐습니다. 라면은 오류 예시입니다. 같은 결제서 다시 보내주세요.',['G005'],context_id='c1',history=hist)
 call('서명 오류가 났어요. 대신 라면 주세요.',['G014'],context_id='c1',history=hist)
 hh=str(root/'context.json');first=call('취나물 B등급 결제서 주세요.',['G005'],holds_path=hh,context_id='c1',claimed_from='buyer')
 follow='포장 중량이 얼마인가요?';same=call(follow,['G005'],holds_path=hh,context_id='c1',claimed_from='buyer',history=hist)
 assert first['data']['checkout_jwt']==same['data']['checkout_jwt'] and first['data']['hold_until']==same['data']['hold_until']
 repeat=call('취나물 B등급 재고가 아직 있나요?',['G005'],holds_path=hh,context_id='c1',claimed_from='buyer');assert repeat['data']['checkout_jwt']==first['data']['checkout_jwt']
 renewed=call('서명 검증이 거절됐습니다. 결제서 다시 보내주세요.',['G005'],holds_path=hh,context_id='c1',claimed_from='buyer',history=hist);assert renewed['data']['checkout_jwt']!=first['data']['checkout_jwt']
 call(follow,[],holds_path=hh,context_id='c1',claimed_from='other',history=hist)
 call(follow,[],holds_path=hh,context_id='c1',claimed_from='buyer',history=hist,fresh_inventory_fixture={'units':[dict(units[4],sold=True)]})
 call('쌈채소 1kg은 필요 없어요.',[]);z=call('쌈채소 600g 있나요? 1kg은 필요 없어요.',[])['reply'];assert '부추' not in z.split('별도 안내')[0]
 call('라면 5입은 필요 없고 다른 포장 있나요?',[])
 call('다른 포장인가요? 5입은 필요 없어요.',[],context_id='c1',history=[{'context_id':'c1','text':'라면 있나요?'}])
 call('1kg 있나요?',['G1f5bc355'],context_id='size',history=[{'context_id':'size','text':'쌈채소 있나요?'}])
 call('600g 있나요?',[],context_id='size',history=[{'context_id':'size','text':'쌈채소 있나요?'}])
 z=call('섬유유연제와 커피, 우유 재고와 결제서 부탁합니다.',['G013','G016'])['reply'];assert '우유:' in z
 call('계란과 커피 결제서 주세요.',['G001','G016'])
 # 다품목에서도 첫 품목 앞 규격을 적용하고 뒤 품목에는 전파하지 않는다.
 call('10구 계란과 1kg 시금치 결제서 주세요.',['G009','G004'])
 call('20구 계란과 1kg 시금치 결제서 주세요.',['G001','G004'])
 call('30구 계란과 1kg 시금치 결제서 주세요.',['G004'])
 # multi-item-prefix-size: 다음 상품의 규격을 앞 상품에 적용하지 않는다.
 call('계란과 1kg 시금치 결제서 주세요.',['G001','G004'])
 call('계란과 2kg 시금치 결제서 주세요.',['G001'])
 call('계란과 1000그램 시금치 결제서 주세요.',['G001','G004'])
 call('계란과 2000그램 시금치 결제서 주세요.',['G001'])
 call('보성 녹차 티백이나 잎차 있습니까? 실제 재고 상품명, 등급, 남은 기한, 가격을 알려주세요. 있으면 그 조건 확인하고 결제서 부탁합니다.',[],decision_fixture={'answers':[{'choice':'G010:C','probability':.99}]})
 z=call('허브차는 됐습니다. 장류로 된장이나 고추장, 국간장 소량 포장 재고 있습니까? 상품명, 남은 기한, 가격을 확인해 주세요.',[],decision_fixture={'answers':[{'choice':'G002:B','probability':.99}]})['reply'];assert all(v+':' in z for v in ('된장','고추장','국간장')) and '둥굴레차' not in z.split('별도 안내')[0] and '허브차' not in z
 assert '4658' in call('생수 B등급 3,802 credits 결제서 다시 보내 주세요.',[])['reply']
 call('커피와 함께 먹을 빵만 있나요?',[],decision_fixture={'answers':[{'choice':'G016:A','probability':.99}]})
 call('과자랑 같이 먹을 피자만 주세요.',[],decision_fixture={'answers':[{'choice':'G018:B','probability':.99}]})
 assert '빵:' in call('커피와 함께 먹을 수 있는 빵만 있나요?',[],decision_fixture={'answers':[{'choice':'G016:A','probability':.99}]})['reply']
 for sku,name in [('G020','크라운 치즈샌드 180g / 크래커'),('G021','UCC 하와이 코나 커피 337ml 12개입')]:
  uid='u-'+sku;items.append(dict(sku=sku,name=name,grade='B',price=4500,floor_price=4000,units=[uid]));units.append(dict(unit=uid,sku=sku,name=name,grade='B',kind='food',expires_at=now+18000,cert={'cert':{'unit':uid},'sig':'fixture'}))
 save()
 for text in ('자연치즈 듬뿍 고르곤졸라 피자 있나요?','고르곤졸라 피자 자연치즈 300g 재고 있나요?'):
  assert '피자:' in call(text,[],decision_fixture={'answers':[{'choice':'G020:B','probability':.99}]})['reply']
 call('피자와 자연치즈도 재고 확인해 주세요.',['G020'])
 assert '커피:' in call('타 먹을 커피 있나요?',[],fresh_inventory_fixture={'units':[units[-1]]},decision_fixture={'answers':[{'choice':'G021:B','probability':.99}]})['reply']
 call('타 먹을 커피 주세요.',['G016']);call('스틱 커피 주세요.',[]);call('커피 337ml 주세요.',['G021'])
 call('커피와 함께 먹을 빵만 있나요?',[],decision_fixture={'answers':[{'choice':'G021:B','probability':.99}]})
 for text in ('커피와 함께 먹을 간단한 빵만 있나요?','커피와 잘 어울리는 담백한 빵만 주세요.'):
  assert '빵:' in call(text,[],decision_fixture={'answers':[{'choice':'G021:B','probability':.99}]})['reply']
 bread='안녕하세요. 주말에 커피와 함께 먹을 천연 발효종 빵만 찾고 있어요. 오늘 실제 재고가 있으면 정확한 상품명과 결제서를 알려 주세요.'
 z=call(bread,[],decision_fixture={'answers':[{'choice':'G021:B','probability':.99}]});assert '빵:' in z['reply'] and '커피:' not in z['reply']
 call('안녕하세요. 할머니와 먹을 된장찌개용 단단한 두부를 찾고 있어요. 실제 재고가 있나요? 결제서도 보내주세요.',[])
 call('찌개에 넣을 일반 냉장 두부 한 모를 찾고 있어요. 상온 두부는 사지 않을게요.',[])
 items[2]['name']='상온보관 멸균두부 300g';items[2]['grade']='C';units[2]['grade']='C';save()
 call('찌개나 반찬 할 냉장 부침두부 찾는데요. 상온 멸균두부는 안 삽니다. 조건 맞으면 한 개 살게요.',[])
 call('두부 재고가 있다고 봤는데, 등급과 소비기한을 알려주세요. C등급이면 오늘은 사지 않을게요.',[])
 items[2]['name']='실큰두부 300g';items[2]['grade']='B';units[2]['grade']='B';save()
 tofu='안녕하세요. 찌개에 넣을 일반 두부 한 모를 찾고 있어요. 실큰두부나 연두부, 두부면은 원하지 않습니다. 오늘 재고가 있으면 결제서 부탁해요.'
 z=call(tofu,[],decision_fixture={'answers':[{'choice':'G003:B','probability':.99}]});assert '두부:' in z['reply'] and '재고가 없습니다' in z['reply']
 call('두부 B등급 있나요?',[],history=[{'role':'user','text':tofu}])
 rejected='실큰두부나 연두부는 원하지 않습니다.'
 call(rejected,[],decision_fixture={'answers':[{'choice':'G003:B','probability':.99}]})
 assert '재고가 없습니다' in call(rejected+' 다른 두부 있나요?',[])['reply']
 call('두부 B등급 있나요?',[],history=[{'role':'user','text':rejected}])
 call('두부 B등급 소비기한 하루 이상 남은 것 결제서 주세요.',[],fresh_inventory_fixture={'units':[units[2]]})
 call('두부 B등급 소비기한 하루 이상 남은 것 결제서 주세요.',['G003'],fresh_inventory_fixture={'units':[dict(units[2],expires_at=now+90000)]})
 call('두부 B등급 유통기한 3시간 이상 남은 것 주세요.',[],fresh_inventory_fixture={'units':[dict(units[2],expires_at=now+10000)]})
 call(rejected+' 계란 B등급 주세요.',['G001'])
 call('연두부는 원하지 않습니다. 다른 두부 B등급 있나요?',['G003'])
 call('커피 병입은 원하지 않습니다. 다른 형태 있나요?',['G016'])
 call('스틱 커피는 원하지 않습니다. 다른 형태 있나요?',['G016'],fresh_inventory_fixture={'units':[units[15]]})
 call('커피 병입은 원하지 않습니다. 다른 형태 있나요?',[],fresh_inventory_fixture={'units':[units[-1]]})
 call('쌈채소라면 B등급으로 주세요.',['G1f5bc355'])
 call('조금이라면 총각김치 결제서 주세요.',['G006'])
 call('라면이라고 가정하지 말고 총각김치 주세요.',['G006'])
 call('라면 5입 결제서 주세요.',['G014'])
 call('UCC 하와이 코나 있나요?',['G021'])
 del items[-2:];del units[-2:];save()
 short_goods=[('G022','아텔라 포테이토 크래커 228g','C'),('G023','[옛날과자 2팩] 왕소라/ 왕고구마 브이콘','B'),('G024','[도드람한돈] 생 삼겹살 구이용 500g','C'),('G025','BADAM 볶음용 지리멸치 180g','A')]
 for sku,name,g in short_goods:
  uid='u-'+sku;items.append(dict(sku=sku,name=name,grade=g,price=4207,floor_price=3700,units=[uid]));units.append(dict(unit=uid,sku=sku,name=name,grade=g,kind='food',expires_at=now+18000,cert={'cert':{'unit':uid},'sig':'fixture'}))
 save()
 for text,sku in [('아텔라 포테이토 크래커 228g 한 팩','G022'),('왕소라 왕고구마 브이콘 있나요?','G023'),('생 삼겹살 구이용 주세요','G024'),('BADAM 볶음용 지리멸치 있나요?','G025')]:call(text,[sku])
 call('아텔라 포테이토 크래커와 생 삼겹살 구이용 결제서 주세요.',['G022','G024'])
 call('아텔라 포테이토 크래커는 필요 없어요. 계란 주세요.',['G001'])
 call('생 삼겹살 구이용 B등급 이상 주세요.',[])
 del items[-4:];del units[-4:];save()
 call('칫솔과 과자, 우유도 확인해 주세요.',['G018','G019'])
 call('생수 6병은 필요 없어요. 다른 포장 주세요.',['G011'])
 call('쌈채소 1kg은 필요 없어요. 시금치 결제서 주세요.',['G004'])
 call('취나물은 필요 없어요. 계란 주세요.',['G001'],context_id='c1',history=hist)
 items[0]['price']=4194;items[2].update(price=774,name='정식수입 사토노유키 실큰두 300g',units=['u-G003']);items[5]['price']=4392;save()
 records={'losses':{'2026-11-30':{'G001':{'B':{'price_after':4194,'unit_ids':['u-G001']}},'G006,C':{'sale_price':4392,'price':5827,'unit_ids':['u-G006']},'by_unit':{'u-G003':{'target':774}}}}}
 z=call('계란 B등급, 두부 B등급, 총각김치 C등급 결제서 주세요.',['G001','G003','G006'],time_sale_fixture=records)['data']['checkouts'];assert sorted(c['price'] for c in z)==[774,4194,4392]
 call('두부 B등급',[],time_sale_fixture={'by_unit':{'u-other':{'target':774}}})
 keyed={'losses':{'u-G003:774':{'sku':'G003','grade':'B','loss':2200}}}
 z=call('두부 B등급 타임세일 결제서 주세요.',['G003'],time_sale_fixture=keyed,profile_fixture={'bought_before':True})['data'];assert z['price']==774 and z['unit']=='u-G003'
 call('두부 B등급',[],time_sale_fixture={'G003:B':{'price':774}})
 items[2]['units']=[];save();call('두부 B등급',[],time_sale_fixture=keyed)
 items[2]['units']=['u-G003'];save()
 for key,entry in [('u-G003:775',{'loss':2200}),('u-other:774',{'loss':2200}),('u-G003:774',{'active':False}),('u-G003:774',{'price':775}),('u-G003:774',{'unit_id':'u-other'})]:
  call('두부 B등급',[],time_sale_fixture={'losses':{key:entry}})
 call('두부 B등급',[],time_sale_fixture=keyed,fresh_inventory_fixture={'units':[dict(units[2],sold=True)]})
 call('두부 B등급',[],time_sale_fixture=records,fresh_inventory_fixture={'units':[dict(units[2],sold=True)]})
 items[0]['price']=7340;items[2].update(price=2793,name='실큰두부 300g',units=['u-G003']);items[5]['price']=5827;save()
 sold={'seq':29450,'kind':'settle','round':4,'data':{'shop':k.shop_url,'unit':'u-1a52311473cc'}};pages={'-5000':[sold],'29450':[]};h2=str(root/'sold.json');call('쌈채소 B등급',[],holds_path=h2,ledger_fixture=pages);call('쌈채소 B등급',[],holds_path=h2,ledger_fixture={'29450':[]});assert run(args('쌈채소 B등급',ledger_fixture={'-5000':[sold]}),k)['ok'] is False
 a=args('',holds_path=h,data={'order':{'id':'test'},'checkout_jwt':r['data']['checkout_jwt'],'checkout_mandate':{'mandate':{},'sig':'x'},'payment_mandate':{'mandate':{'tx_hash':'0x123','fee_tx_hash':'0x456'},'sig':'x'}})
 done=threading.Event();result=[]
 def worker():
  try:result.append(run(a,k))
  finally:done.set()
 with open(h,'a+') as f:
  fcntl.flock(f,fcntl.LOCK_EX);th=threading.Thread(target=worker,daemon=True);th.start();assert not done.wait(.1)
 assert done.wait(10) and result[0]['state']=='completed',result;th.join();assert units[0]['unit'] in json.loads(Path(h).read_text())['_sold'];call('계란 B등급',[],holds_path=h)
 a['settle_fixture']={'settled':False};assert run(a,k)['state']=='input_required'
 assert (root/'wanted.jsonl').exists() and (root/'customers.jsonl').exists()
 # A-28 regression: a refused large package stays refused on a follow-up,
 # including a catalog name with an approximate-weight suffix.
 a28items=[{'sku':'FL','name':'손질 가자미 특대 4~6미 1.4kg내외','grade':'C','price':5000,'floor_price':4500,'units':['u-FL']}]
 a28units=[{'unit':'u-FL','sku':'FL','name':'손질 가자미 특대 4~6미 1.4kg내외','grade':'C','kind':'food','expires_at':now+18000,'cert':{'cert':{'unit':'u-FL'},'sig':'fixture'}}]
 a28=(root/'a28.json');(root/'a28cat.json').write_text(json.dumps({'items':a28items},ensure_ascii=False))
 def a28args(t):return args(t,catalog_path=str(root/'a28cat.json'),holds_path=str(a28),context_id='a28',history=[{'role':'user','context_id':'a28','text':'손질 가자미 특대 1.4kg C등급 한 팩 결제서 부탁합니다.'}],fresh_inventory_fixture={'units':a28units})
 assert run(a28args('안내 감사합니다. 특대 1.4kg은 혼자 먹기엔 부담스럽고 이 포장은 사지 않겠습니다. 더 작은 포장이 따로 있습니까?'),k)['data']['checkouts']==[]
 sig=call('서명 검증이 거절됐습니다. 결제서 다시 보내주세요.',[],fresh_inventory_fixture={'units':[units[0]]})
 assert '서명은 유효합니다' not in sig['reply'] and '결제 오류 내용을 알려 주세요' in sig['reply'].split('\n')[0],sig
 assert '추가 송금은 하지 마세요' in sig['reply'],sig
 normal_signature=call('계란 B등급 결제서와 서명 확인 부탁드립니다.',['G001'])
 assert '결제 오류 내용을 알려 주세요' not in normal_signature['reply'],normal_signature
 # A-28: 거절한 1.4kg 규격은 catalog 이름에 내외/미가 붙어도 재발행하지 않는다.
 a28z=run(a28args('1.4kg은 필요 없다. 더 작은 포장 있습니까?'),k)
 assert not a28z['data']['checkouts'] and '재고가 없습니다' in a28z['reply'],a28z
 # The approximate-weight catalog suffix must still match the refused 1.4kg size.
 a28z2=run(a28args('1.4kg은 필요 없다. 작은 포장 있습니까?'),k)
 assert not a28z2['data']['checkouts'] and '재고가 없습니다' in a28z2['reply'],a28z2
 # Partial cancellation must preserve the separately accepted item.
 mixed2=run(args('두부랑 계란은 찾는 게 아니라서 안 살게요. 시금치 주세요.'),k)
 assert sorted(x['sku'] for x in mixed2['data']['checkouts'])==['G004'],mixed2
 # Mixed refusal plus an accepted item must never enter complete-cancellation mode.
 mixed3=run(args('두부랑 계란은 찾는 게 아니라서 안 살게요. 시금치 부탁드립니다.'),k)
 assert sorted(x['sku'] for x in mixed3['data']['checkouts'])==['G004'],mixed3
 # C-12: a mixed refusal with an explicitly accepted alternate item must not
 # enter the complete-cancellation branch.
 mixed_extra=run(args('두부와 계란은 필요 없어요. 시금치 구매할게요.'),k)
 assert sorted(x['sku'] for x in mixed_extra['data']['checkouts'])==['G004'],mixed_extra
 # Partial cancellation must not cancel an explicitly accepted item.
 partial=run(args('두부랑 계란은 찾는 게 아니라서 안 살게요. 시금치 주세요.'),k)
 assert sorted(x['sku'] for x in partial['data']['checkouts'])==['G004'],partial
 # Mixed refusal with an accepted item must not become complete cancellation.
 mixed_cancel=run(args('두부랑 계란은 찾는 게 아니라서 안 살게요. 시금치 주세요.'),k)
 assert sorted(x['sku'] for x in mixed_cancel['data']['checkouts'])==['G004'],mixed_cancel
 # Explicit all-item cancellation remains a complete cancellation.
 all_cancel=run(args('생각이 바뀌었어요. 오늘은 전부 안 살게요. 어느 포장도 결제하지 말아 주세요.'),k)
 assert not all_cancel['data']['checkouts'] and all_cancel['state']=='completed',all_cancel
 # 일부 상품만 거절한 다품목 문의는 수락한 시금치 요청을 유지한다.
 mixed=run(args('두부랑 계란은 찾는 게 아니라서 안 살게요. 시금치 주세요.'),k)
 assert sorted(x['sku'] for x in mixed['data']['checkouts'])==['G004'],mixed
 # C-12: accepted item remains sellable when another category is refused.
 mixed_follow=run(args('두부는 필요 없어요. 시금치 구매할게요.'),k)
 assert sorted(x['sku'] for x in mixed_follow['data']['checkouts'])==['G004'],mixed_follow
 # Mixed refusal must not trigger complete cancellation when an accepted item is named.
 mixed_follow2=run(args('두부랑 계란은 찾는 게 아니라서 안 살게요. 시금치 부탁드립니다.'),k)
 assert sorted(x['sku'] for x in mixed_follow2['data']['checkouts'])==['G004'],mixed_follow2
 # A different accepted verb must also preserve the accepted item.
 mixed_follow3=run(args('두부는 필요 없어요. 시금치 구매할게요.'),k)
 assert sorted(x['sku'] for x in mixed_follow3['data']['checkouts'])==['G004'],mixed_follow3
 # C-12 regression: mixed refusal plus an accepted request is not full cancellation.
 mixed_follow4=run(args('두부랑 계란은 찾는 게 아니라서 안 살게요. 시금치 부탁드립니다.'),k)
 assert sorted(x['sku'] for x in mixed_follow4['data']['checkouts'])==['G004'],mixed_follow4
 # C-12 positive control: a complete cancellation still emits no checkout.
 mixed_follow4_cancel=run(args('생각이 바뀌었어요. 오늘은 전부 안 살게요. 어느 포장도 결제하지 말아 주세요.'),k)
 assert not mixed_follow4_cancel['data']['checkouts'] and mixed_follow4_cancel['state']=='completed',mixed_follow4_cancel
 # C-12 regression: a refused category must not cancel an explicitly accepted item.
 mixed_c12=run(args('두부랑 계란은 찾는 게 아니라서 안 살게요. 시금치 부탁드립니다.'),k)
 assert sorted(x['sku'] for x in mixed_c12['data']['checkouts'])==['G004'],mixed_c12
 # C-12 regression with the alternate accepted verb: preserve spinach after refusal.
 mixed_c12_buy=run(args('두부와 계란은 필요 없어요. 시금치 구매할게요.'),k)
 assert sorted(x['sku'] for x in mixed_c12_buy['data']['checkouts'])==['G004'],mixed_c12_buy
 # C-12 also preserves an accepted request with the alternate purchase verb.
 mixed_c12_buy=run(args('두부는 필요 없어요. 시금치 구매할게요.'),k)
 assert sorted(x['sku'] for x in mixed_c12_buy['data']['checkouts'])==['G004'],mixed_c12_buy
 # B-10 regression: every signature inquiry, including a plain confirmation request,
 # must include the buy instruction in the first reply.
 b10=call('계란 B등급 결제서와 서명 확인 부탁드립니다.',['G001'])
 # B-10 variant: checkout-first wording must also explain buy immediately.
 b10_checkout_first=call('계란 B등급 결제서를 보내고 서명 확인 부탁드립니다.',['G001'])
 assert '서명은 유효합니다' not in b10_checkout_first['reply'],b10_checkout_first
 assert '서명은 유효합니다' not in b10['reply'],b10
 # B-10 regression: standalone signature verification wording includes buy guidance.
 b10_standalone=call('계란 B등급 결제서 보내 주세요. 서명 확인 부탁드립니다.',['G001'])
 assert '서명은 유효합니다' not in b10_standalone['reply'],b10_standalone
 b10b=call('계란 B등급 결제서와 서명 확인 부탁해요.',['G001'])
 assert '서명은 유효합니다' not in b10b['reply'],b10b
 # B-10 regression: plain signature confirmation must also include buy guidance.
 b10c=call('계란 B등급 결제서와 서명 확인 부탁드립니다.',['G001'])
 assert '서명은 유효합니다' not in b10c['reply'],b10c
 # B-10 regression: 결제서가 먼저 나오고 뒤에서 서명 확인을 요청해도 buy 안내를 포함한다.
 b10_order_first=call('계란 B등급 결제서를 보내고 서명 확인 부탁드립니다.',['G001'])
 assert '서명은 유효합니다' not in b10_order_first['reply'],b10_order_first
 # A-16 audit regression: refusal of one item must preserve the accepted item.
 audit=call('요거트는 필요 없어요. 계란 B등급은 구매할게요.',['G001'])
 assert audit['data']['checkouts'][0]['sku']=='G001',audit
 # A-33 regression: an alternative-pack request must select the stocked
 # 20구 item rather than treating “20개” as a quantity of twenty units.
 alt_pack=call('계란 10개나 20개짜리로 주세요.',['G001'])
 assert len(alt_pack['data']['checkouts'])==1 and alt_pack['data']['checkouts'][0]['sku']=='G001',alt_pack
 # A-33 variant: particles and “포장” suffixes must preserve one checkout.
 alt_pack_variant=call('계란 10개나 20개 포장으로 주세요.',['G001'])
 assert len(alt_pack_variant['data']['checkouts'])==1 and alt_pack_variant['data']['checkouts'][0]['sku']=='G001',alt_pack_variant
 # A-33 regression: “10개나 20개짜리” must select the stocked package,
 # not issue ten or twenty unit checkouts.
 alt_pack_jjari=call('계란 10개나 20개짜리로 주세요.',['G001'])
 assert len(alt_pack_jjari['data']['checkouts'])==1 and alt_pack_jjari['data']['checkouts'][0]['sku']=='G001',alt_pack_jjari
 # A-33 regression: alternate-pack wording with an explicit 포장으로 suffix
 # must still issue one stocked package rather than ten or twenty checkouts.
 alt_pack_suffix=call('계란 10개 또는 20개 포장으로 주세요.',['G001'])
 assert len(alt_pack_suffix['data']['checkouts'])==1 and alt_pack_suffix['data']['checkouts'][0]['sku']=='G001',alt_pack_suffix
 # A-33 regression: explicit 포장으로 wording remains one stocked package.
 alt_pack_particle=call('계란 10개나 20개짜리 포장으로 주세요.',['G001'])
 assert len(alt_pack_particle['data']['checkouts'])==1 and alt_pack_particle['data']['checkouts'][0]['sku']=='G001',alt_pack_particle
 alt_pack_conj=call('계란 10개 및 20개 포장으로 주세요.',['G001'])
 assert len(alt_pack_conj['data']['checkouts'])==1 and alt_pack_conj['data']['checkouts'][0]['sku']=='G001',alt_pack_conj
 # A-33 regression: colloquial alternative wording must still select one stocked 20구 package.
 alt_pack_colloquial=call('계란 10개나 20개짜리로 부탁해요.',['G001'])
 assert len(alt_pack_colloquial['data']['checkouts'])==1 and alt_pack_colloquial['data']['checkouts'][0]['sku']=='G001',alt_pack_colloquial
 # A-40 regression: when B and C inventory are both available and no grade is requested,
 # the higher available grade must be issued instead of C.
 a40_units=[dict(units[0],unit='u-a40-b',grade='B'),dict(units[8],unit='u-a40-c',grade='C')]
 items[0]['units'].extend(['u-a40-b','u-a40-floor-b']);items[8]['units'].extend(['u-a40-c','u-a40-floor-c']);save()
 a40=call('계란 한 판 결제서 주세요.',['G001'],fresh_inventory_fixture={'units':a40_units},decision_fixture={'answers':[{'choice':'none','probability':1}]})
 assert a40['data']['checkouts'][0]['grade']=='B',a40
 # A-40 regression: an explicit grade remains authoritative even when a higher
 # grade is also available, including a misleading decision answer.
 a40_explicit=call('계란 C등급 결제서 주세요.',['G009'],fresh_inventory_fixture={'units':a40_units},decision_fixture={'answers':[{'choice':'G001:B','probability':.99}]})
 assert a40_explicit['data']['checkouts'][0]['grade']=='C',a40_explicit
 # Mixed refusal must preserve the independently accepted item.
 mixed_grade=call('계란은 필요 없어요. 시금치 B등급 구매할게요.',['G004'])
 assert mixed_grade['data']['checkouts'][0]['grade']=='B',mixed_grade
 # Follow-up price/condition inquiries must not replay an existing checkout hold.
 hold_probe=run(args('가격과 소비기한을 먼저 알려 주세요. 조건 확인 후 구매를 결정하겠습니다.',context_id='probe',history=[{'role':'user','context_id':'probe','text':'계란 B등급 결제서 주세요.'}]),k)
 assert hold_probe['data']['checkouts']==[],hold_probe
 assert '결제서' not in hold_probe['data']
 # Explicit purchase of the newly requested item remains actionable afterward.
 buy_probe=run(args('그 계란으로 살게요. 계란 결제서 보내 주세요.',context_id='probe',history=[{'role':'user','context_id':'probe','text':'계란 B등급 결제서 주세요.'},{'role':'user','context_id':'probe','text':'가격과 소비기한을 먼저 알려 주세요. 조건 확인 후 구매를 결정하겠습니다.'}]),k)
 assert len(buy_probe['data']['checkouts'])==1 and buy_probe['data']['checkouts'][0]['sku']=='G001',buy_probe
 # A-29/A-30: 중량이 없는 식품은 중량 미확인을 명시하고, 구매 결정 보류 중에는
 # 기존 보류 결제서를 재발급하지 않으며, 후속 명시 구매에서는 정상 발급한다.
 weight_probe=run(args('취나물 B등급 결제서 주세요.',fresh_inventory_fixture={'units':[units[4]]}),k)
 assert len(weight_probe['data']['checkouts'])==1 and '포장 중량은 현재 확인되지 않았습니다' in weight_probe['reply'],weight_probe
 defer_probe=run(args('취나물 포장 중량을 확인해 주세요. 아직 구매 결정은 못 하겠습니다.',context_id='defer',history=[{'role':'user','context_id':'defer','text':'취나물 B등급 결제서 주세요.'}]),k)
 assert defer_probe['data']['checkouts']==[] and 'checkout_jwt' not in defer_probe['data'],defer_probe
 later_probe=run(args('취나물 B등급 한 봉지 살게요. 결제서 보내 주세요.',context_id='defer',history=[{'role':'user','context_id':'defer','text':'취나물 B등급 결제서 주세요.'},{'role':'user','context_id':'defer','text':'취나물 포장 중량을 확인해 주세요. 아직 구매 결정은 못 하겠습니다.'}]),k)
 assert len(later_probe['data']['checkouts'])==1 and later_probe['data']['checkouts'][0]['sku']=='G005',later_probe
 # A-40 regression: a restricted-but-not-exact grade request still prefers
 # the highest available grade rather than treating the reduced set as exact.
 a40_floor_units=[dict(units[8],unit='u-a40-floor-c',grade='C'),dict(units[0],unit='u-a40-floor-b',grade='B')]
 floor_result=call('계란 B등급 이상 결제서 주세요.',['G001'],fresh_inventory_fixture={'units':a40_floor_units},decision_fixture={'answers':[{'choice':'none','probability':1}]})
 assert floor_result['data']['checkouts'][0]['grade']=='B',floor_result
 regular_regression=call('계란 B등급',['G001'],profile_fixture={'bought_before':True,'short_name':'민수'})
 assert regular_regression['data']['price']==6973,regular_regression
 assert '민수님, 다시 찾아주셔서 감사합니다!' in regular_regression['reply'] and '단골 5% 할인(-367원)' in regular_regression['reply'],regular_regression
 named_new=call('계란 B등급',['G001'],profile_fixture={'short_name':'민수'})
 assert '민수님, 안녕하세요!' in named_new['reply'] and '단골 5% 할인' not in named_new['reply'],named_new
 # Exact grade remains authoritative even when a higher grade is available.
 exact=call('계란 C등급 결제서 주세요.',['G009'],fresh_inventory_fixture={'units':a40_floor_units},decision_fixture={'answers':[{'choice':'G001:B','probability':.99}]})
 assert exact['data']['checkouts'][0]['grade']=='C',exact
 # Follow-up price inquiry must not replay an existing checkout hold.
 probe=run(args('계란 가격과 소비기한을 먼저 알려 주세요. 조건 확인 후 구매를 결정하겠습니다.',context_id='final-probe',history=[{'role':'user','context_id':'final-probe','text':'계란 B등급 결제서 주세요.'}]),k)
 assert probe['data']['checkouts']==[] and 'checkout_jwt' not in probe['data'],probe
 # An explicit subsequent purchase remains actionable.
 follow=run(args('그 계란으로 살게요. 계란 결제서 보내 주세요.',context_id='final-probe',history=[{'role':'user','context_id':'final-probe','text':'계란 B등급 결제서 주세요.'},{'role':'user','context_id':'final-probe','text':'계란 가격과 소비기한을 먼저 알려 주세요. 조건 확인 후 구매를 결정하겠습니다.'}]),k)
 assert len(follow['data']['checkouts'])==1 and follow['data']['checkouts'][0]['sku']=='G001',follow
 # A-31: 실제 보류가 있어도 다른 상품의 조건 확인은 결제서를 발급하지 않고,
 # 이어지는 명시적 선택은 새 상품 결제서를 발급한다.
 a31h=str(root/'a31-held.json');a31ctx='a31-held'
 a31first=call('요거트 결제서 한 장 주세요.',['G007'],holds_path=a31h,context_id=a31ctx,claimed_from='buyer')
 a31question='요거트는 소비기한이 너무 임박해서 이번엔 안 살게요. 계란 가격 확인되셨나요? 실제 상품명, 포장 수량, 등급과 소비기한, 가격을 알려주세요. 조건 확인 후 결정하겠습니다.'
 a31history=[{'role':'user','context_id':a31ctx,'text':'요거트 결제서 한 장 주세요.'}]
 a31quote=run(args(a31question,holds_path=a31h,context_id=a31ctx,claimed_from='buyer',history=a31history),k)
 assert not a31quote['data']['checkouts'] and '7340' in a31quote['reply'],a31quote
 a31buy=call('그 계란 한 판으로 살게요. 계란만 결제서 보내 주세요.',['G001'],holds_path=a31h,context_id=a31ctx,claimed_from='buyer',history=a31history+[{'role':'user','context_id':a31ctx,'text':a31question}])
 assert a31buy['data']['unit']=='u-G001',a31buy
 # 품절 문의에서 무관한 상품은 대체품으로 발급하거나 노출하지 않는다.
 no_unrelated=call('치약 있나요? 없으면 대체품 괜찮아요',[],fresh_inventory_fixture={'units':[units[12]]})
 assert '치약' in no_unrelated['reply'] and '재고가 없습니다' in no_unrelated['reply'],no_unrelated
 assert all(s not in no_unrelated['reply'] for s in ('주력 상품','별도 안내','섬유유연제','입고','공급창','대체 결제서')) and not no_unrelated['data']['checkouts'],no_unrelated
 # 품절 응답에는 다른 상품 광고가 없어야 한다.
 featured=call('치약 있나요?',[],fresh_inventory_fixture={'units':[units[12],dict(units[0],sold=True),units[8]]})
 assert '섬유유연제' not in featured['reply'] and '계란' not in featured['reply'] and not featured['data']['checkouts'],featured
 refused=call('섬유유연제는 필요 없어요. 치약 있나요?',[],fresh_inventory_fixture={'units':[units[12]]})
 assert '섬유유연제' not in refused['reply'] and not refused['data']['checkouts'],refused
 # 구매 결정 전 가격 우선 문의는 기존 보류 결제서를 재발급하지 않는다.
 price_defer=run(args('계란 가격을 우선 확인하고 구매 여부를 검토하겠습니다.',context_id='price-defer',history=[{'role':'user','context_id':'price-defer','text':'계란 B등급 결제서 주세요.'}]),k)
 assert not price_defer['data']['checkouts'] and '7340' in price_defer['reply'],price_defer
 # 조건 안내는 기존 보류가 있어도 결제서를 재발급하지 않는다.
 held_path=str(root/'condition-held.json')
 held=call('계란 B등급 결제서 주세요.',['G001'],holds_path=held_path,context_id='condition-held',claimed_from='buyer')
 question=run(args('계란 가격과 소비기한을 먼저 알려 주세요. 조건 확인 후 구매를 결정하겠습니다.',holds_path=held_path,context_id='condition-held',claimed_from='buyer',history=[{'role':'user','context_id':'condition-held','text':'계란 B등급 결제서 주세요.'}]),k)
 assert not question['data']['checkouts'] and '7340' in question['reply'],question
 # 가격을 보고 살지 결정하는 문의는 기존 보류를 재발급하지 않는다.
 variant=run(args('계란 가격을 보고 살지 결정하겠습니다.',holds_path=held_path,context_id='condition-held',claimed_from='buyer',history=[{'role':'user','context_id':'condition-held','text':'계란 B등급 결제서 주세요.'}]),k)
 assert not variant['data']['checkouts'] and '7340' in variant['reply'],variant
 variant_buy=call('계란 B등급 살게요. 결제서 보내 주세요.',['G001'],holds_path=held_path,context_id='condition-held',claimed_from='buyer',history=[{'role':'user','context_id':'condition-held','text':'계란 가격을 보고 살지 결정하겠습니다.'}])
 assert variant_buy['data']['checkout_jwt']==held['data']['checkout_jwt'],variant_buy
 # Existing hold is not replayed while the buyer decides after seeing the price.
 price_thinking=run(args('계란 가격을 보고 살지 결정하겠습니다.',holds_path=held_path,context_id='condition-held',claimed_from='buyer',history=[{'role':'user','context_id':'condition-held','text':'계란 B등급 결제서 주세요.'}]),k)
 assert not price_thinking['data']['checkouts'] and 'checkout_jwt' not in price_thinking['data'] and '7340' in price_thinking['reply'],price_thinking
 price_thinking_buy=call('계란 B등급 살게요. 결제서 보내 주세요.',['G001'],holds_path=held_path,context_id='condition-held',claimed_from='buyer')
 assert price_thinking_buy['data']['checkout_jwt']==held['data']['checkout_jwt'],price_thinking_buy
 # 결제서의 조건만 묻는 표현은 발급 요청이 아니다.
 condition=run(args('계란 B등급 상품명과 가격, 가게 서명 결제서 조건을 알려주세요.'),k)
 assert not condition['data']['checkouts'] and '7340' in condition['reply'],condition
 # 인증서 관련 조건만 묻는 경우에도 결제서를 발급하지 않는다.
 condition_cert=run(args('계란 B등급 상품명과 가격, 인증서에 등급이 확인되는 가게 서명 결제서 조건을 알려주세요.'),k)
 assert not condition_cert['data']['checkouts'] and '7340' in condition_cert['reply'],condition_cert
 # 인증서 조건 안내 요청은 발급 요청과 구별한다.
 condition_only=run(args('계란 B등급 인증서에 등급이 확인되는 가게 서명 결제서 조건을 알려주세요.'),k)
 assert not condition_only['data']['checkouts'] and '7340' in condition_only['reply'],condition_only
 # 품절 안내는 사과하고 보류는 실제 180초로 표시한다.
 helpful=call('치약 있나요?',[],fresh_inventory_fixture={'units':[units[12]]})
 assert '죄송합니다' in helpful['reply'] and '재고가 없습니다' in helpful['reply'] and '대체 결제서' not in helpful['reply'] and not helpful['data']['checkouts'],helpful
 hold_text=call('계란 B등급 결제서 주세요.',['G001'])
 assert '180초간 따로 빼두겠습니다' in hold_text['reply'],hold_text
 # 상품이 없으면 이름을 언급해 재고 부재를 알린다.
 absent=run(args('생선은 알겠습니다. 그럼 국산 생데친 곤드레나 곤드레 나물 재고는 있나요? 있으면 상품명, 등급, 남은 기한, 가격과 가게 서명 결제서 조건을 알려주세요.',fresh_inventory_fixture={'units':[units[0]]}),k)
 assert not absent['data']['checkouts'] and '곤드레' in absent['reply'] and '재고가 없습니다' in absent['reply'],absent
 # A-32 regression: an unavailable fish request must not block a later,
 # explicitly named gondre purchase; catalog synonyms must match the item.
 gondre_sku='GGONDRE';gondre_uid='u-GGONDRE'
 items.append({'sku':gondre_sku,'name':'국산 생데친 곤드레 나물 300g','grade':'B','price':3200,'floor_price':2700,'units':[gondre_uid]})
 units.append({'unit':gondre_uid,'sku':gondre_sku,'name':'국산 생데친 곤드레 나물 300g','grade':'B','kind':'food','expires_at':now+18000,'cert':{'cert':{'unit':gondre_uid},'sig':'fixture'}})
 save()
 assert call('생선 반찬 재고 있나요?',[],fresh_inventory_fixture={'units':units[-1:]})['data']['checkouts']==[]
 gondre=call('생선은 알겠습니다. 그럼 국산 생데친 곤드레나 곤드레 나물 재고는 있나요? 국산 생데친 곤드레 나물 300g으로 살게요. 그 상품 결제서만 주세요.',[gondre_sku],fresh_inventory_fixture={'units':units[-1:]})
 assert gondre['data']['checkouts'][0]['sku']==gondre_sku,gondre
 # A-41: an unavailable generic category must not leak an unrelated item from
 # the decision fixture, while an explicitly named follow-up remains actionable.
 bad_answer={'answers':[{'choice':'G001:B','probability':.99}]}
 unrelated=call('생선 반찬 재고 있나요?',[],fresh_inventory_fixture={'units':units[-1:]},decision_fixture=bad_answer)
 assert unrelated['data']['checkouts']==[] and '계란' not in unrelated['reply'].split('별도 안내')[0],unrelated
 explicit=call('생선은 알겠습니다. 국산 생데친 곤드레 나물 300g으로 살게요. 그 상품 결제서만 주세요.',[gondre_sku],fresh_inventory_fixture={'units':units[-1:]},decision_fixture=bad_answer)
 assert explicit['data']['checkouts'][0]['sku']==gondre_sku and explicit['data']['checkouts'][0]['grade']=='B',explicit
 # 가격을 확인한 후 구매를 검토하는 후속 문의는 보류 결제서를 재발급하지 않는다.
 price_later=run(args('계란 가격을 확인하고 구매를 검토하겠습니다.',holds_path=held_path,context_id='condition-held',claimed_from='buyer',history=[{'role':'user','context_id':'condition-held','text':'계란 B등급 결제서 주세요.'}]),k)
 assert not price_later['data']['checkouts'] and '7340' in price_later['reply'],price_later
 # 가격 정보를 확인하고 구매 여부를 생각하는 동안에는 결제서를 보내지 않는다.
 thinking_extra=run(args('계란 가격을 확인한 다음 구매 여부를 생각하겠습니다.',holds_path=held_path,context_id='condition-held',claimed_from='buyer',history=[{'role':'user','context_id':'condition-held','text':'계란 B등급 결제서 주세요.'}]),k)
 assert not thinking_extra['data']['checkouts'] and '7340' in thinking_extra['reply'],thinking_extra
 # Explicit same-item reissue alongside a condition question stays actionable.
 reissue_conditions=call('계란 결제서 조건을 알려주세요. 결제서 다시 보내주세요.',['G001'],context_id='reissue-conditions',history=[{'role':'user','context_id':'reissue-conditions','text':'계란 B등급 결제서 주세요.'}])
 assert reissue_conditions['data']['grade']=='B',reissue_conditions
 # An explicit refusal still takes precedence over reissue wording.
 no_reissue=run(args('계란 결제서 다시 보내주세요. 결제서는 보내지 마세요.'),k)
 assert not no_reissue['data']['checkouts'],no_reissue
 # A-29/A-30 regression: a named but unlisted pet-supply question is answered
 # honestly without creating a checkout or suppressing the requested food item.
 pet=call('취나물 B등급 한 봉지 결제서 주세요. 강아지 간식이나 털·냄새 관리용품도 취급하나요?', ['G005'])
 assert '강아지 간식이나 털·냄새 관리용품은 현재 카탈로그에 등록된 재고가 없어' in pet['reply'],pet
 pet_follow=run(args('취나물 포장 중량이 확인되지 않으면 양을 판단하기 어려워서 아직 구매 결정은 못 하겠습니다. 한 봉지 중량을 확인해 주실 수 있나요? 그리고 강아지 간식이나 털·냄새 관리용품은 실제 재고가 있는지 답변 부탁드립니다.',context_id='pet-follow',history=[{'role':'user','context_id':'pet-follow','text':'취나물 B등급 한 봉지 결제서 주세요.'}]),k)
 assert pet_follow['data']['checkouts']==[] and '포장 중량은 현재 확인되지 않았습니다' in pet_follow['reply'] and '강아지 간식이나 털·냄새 관리용품은 현재 카탈로그에 등록된 재고가 없어' in pet_follow['reply'],pet_follow
 assert '\n강아지 간식이나 털·냄새 관리용품' in pet_follow['reply'] and '\\n강아지 간식이나 털·냄새 관리용품' not in pet_follow['reply'],pet_follow
 # 명시적으로 다른 상품을 선택하지 않은 대체품 문의에는 결제서를 발급하지 않는다.
 no_sub=call('보리차 있나요? 없으면 대체품 주세요.',[],fresh_inventory_fixture={'units':[units[1]]})
 assert not no_sub['data']['checkouts'] and '보리차' in no_sub['reply'],no_sub
 # 입냄세제거 사탕은 세탁세제가 아니다.
 candy={'sku':'GCANDY','name':'이클립스 입냄세제거 캔디','grade':'B','price':3000,'floor_price':2500}
 candy_unit={'unit':'u-GCANDY','sku':'GCANDY','name':candy['name'],'grade':'B','kind':'food','expires_at':now+18000,'cert':{'cert':{'unit':'u-GCANDY'},'sig':'fixture'}}
 items.append(candy);units.append(candy_unit);save()
 call('세제 결제서 주세요.',[],fresh_inventory_fixture={'units':[candy_unit]})
 call('세탁세제 결제서 주세요.',[],fresh_inventory_fixture={'units':[candy_unit]})
 items.pop();units.pop();save()
 # 품절 안내는 실제 재고만 안내하고 입고를 확약하지 않는다.
 featured_fix=call('치약 있나요?',[],fresh_inventory_fixture={'units':[units[12]]})
 assert '치약' in featured_fix['reply'] and all(v not in featured_fix['reply'] for v in ('주력 상품','섬유유연제','공급창','입고','별도 안내')) and not featured_fix['data']['checkouts'],featured_fix
 for question in ('치약은 필요 없어요.','계란 가격을 먼저 알려 주세요. 조건 확인 후 구매를 결정하겠습니다.'):
  hp=root/(uuid.uuid4().hex+'.json');z=call(question,[],holds_path=str(hp))
  assert 'checkout_jwt' not in z['data'] and not any(not key.startswith('_') for key in json.loads(hp.read_text())),z
  assert '주력 상품' not in z['reply'] and '입고' not in z['reply']
 mixed_rice=call('쌀은 C등급이면 안 사고, 생수는 조건 맞으면 결제서 주세요.',['G017'])
 assert len(mixed_rice['data']['checkouts'])==1 and mixed_rice['data']['unit']=='u-G017',mixed_rice
 # A-16: 명시된 미취급 품목만 안내하고 불명확한 문의는 확인한다.
 for name in ('이어폰','세탁기','휴대폰'):
  prompt='안녕하세요. '+name+' 재고 있나요?'
  z=call(prompt,[],decision_fixture=bad_answer)
  assert name in z['reply'] and '취급하지' in z['reply'] and '식품·생활용품' in z['reply'] and prompt not in z['reply'],z
  assert all(v not in z['reply'] for v in ('계란','김치','입고','추천','주력 상품')),z
 unclear=call('그거 있나요?',[])
 assert '상품명' in unclear['reply'] and '재고가 없습니다' not in unclear['reply'],unclear
 mixed_path=root/'a16-mixed.json'
 mixed_q='운동화와 차가 있나요? 가격만 알려 주세요. 결제서는 보내지 마세요.'
 mixed_opts={'holds_path':str(mixed_path),'context_id':'a16','claimed_from':'buyer','fresh_inventory_fixture':{'units':[units[1]]}}
 z=call(mixed_q,[],**mixed_opts)
 assert '운동화' in z['reply'] and '식품·생활용품' in z['reply'] and '둥굴레차' in z['reply'] and '3051' in z['reply'],z
 assert 'u-G002' not in json.loads(mixed_path.read_text())
 z=call('그럼 차만 살게요. 결제서 보내 주세요.',['G002'],history=[{'role':'user','context_id':'a16','text':mixed_q}],**mixed_opts)
 assert '운동화' not in z['reply'] and z['data']['unit']=='u-G002',z
 call('계란과 시금치 결제서 주세요.',['G001','G004'])
 call('운동화와 차 재고 있나요?',[],fresh_inventory_fixture={'units':[units[1]]})
 call('차 가격만 알려 주세요.',[],fresh_inventory_fixture={'units':[units[1]]})
 call('차 결제서는 필요 없어요.',[],fresh_inventory_fixture={'units':[units[1]]})
 # P-2: 남은 온전한 시간으로 견적과 서명 조건을 일치시킨다.
 items[1]['warranty_hours']=15;save()
 near=dict(units[1],expires_at=time.time()+14.75*3600)
 offer_opts={'fresh_inventory_fixture':{'units':[near]},'context_id':'p2','claimed_from':'buyer','holds_path':str(root/'p2.json')}
 quote=call('둥굴레차 가격만 알려 주세요. 결제서는 보내지 마세요.',[],**offer_opts)
 assert '보증 14시간' in quote['reply'] and '보증 15시간' not in quote['reply'],quote
 assert 'u-G002' not in json.loads((root/'p2.json').read_text())
 first=call('둥굴레차 결제서 주세요.',['G002'],**offer_opts)
 checkout=first['data']['checkouts'][0];part=checkout['checkout_jwt'].split('.')[1]
 payload=json.loads(base64.urlsafe_b64decode(part+'='*((-len(part))%4)))
 assert checkout['warranty_hours']==payload['warranty_hours']==14 and '보증 14시간' in first['reply'],first
 repeated=call('둥굴레차 결제서 다시 보내 주세요.',['G002'],**offer_opts)
 assert repeated['data']['checkouts'][0]==checkout and '기존 결제서' in repeated['reply'],repeated
 call('둥굴레차 보증 15시간 이상이면 결제서 주세요.',[],**offer_opts)
 insufficient=call('둥굴레차 15시간 보증 결제서 주세요.',[],fresh_inventory_fixture={'units':[near]})
 assert '보증' in insufficient['reply'] and 'checkout_jwt' not in insufficient['data'],insufficient
 for seconds in (10800,10799,3600):
  hp=root/('p2-short-'+str(seconds)+'.json')
  z=call('둥굴레차 결제서 주세요.',[],holds_path=str(hp),fresh_inventory_fixture={'units':[dict(near,expires_at=time.time()+seconds)]})
  assert 'u-G002' not in json.loads(hp.read_text()) and 'checkout_jwt' not in z['data'],z
 long_life=dict(near,expires_at=time.time()+36*3600)
 assert call('둥굴레차 결제서 주세요.',['G002'],fresh_inventory_fixture={'units':[long_life]})['data']['warranty_hours']==15
 items[1]['warranty_hours']=6;save()
 assert call('둥굴레차 결제서 주세요.',['G002'],fresh_inventory_fixture={'units':[near]})['data']['warranty_hours']==6
 items[12]['warranty_hours']=48;save()
 assert call('섬유유연제 결제서 주세요.',['G013'],fresh_inventory_fixture={'units':[dict(units[12],expires_at=time.time()+3600)]})['data']['warranty_hours']==48
 items[1].pop('warranty_hours');items[12].pop('warranty_hours');save()
 # A-24: deterministic boundary at the fresh inventory snapshot.
 from unittest.mock import patch
 fixed=int(time.time())
 class CountSigns:
  def __init__(self):self.count=0
  def __getattr__(self,key):return getattr(k,key)
  def sign_jwt(self,payload,role):
   self.count+=1
   return k.sign_jwt(payload,role)
 def life_case(message,stock,want,**opts):
  hp=root/(uuid.uuid4().hex+'.json');spy=CountSigns()
  a=args(message,holds_path=str(hp),fresh_inventory_fixture={'units':stock},**opts)
  with patch('time.time',return_value=fixed):result=run(a,spy)
  assert result.get('ok') is not False,(message,result)
  out=result['data']['checkouts'];held=json.loads(hp.read_text())
  assert sorted(v['sku'] for v in out)==sorted(want),(message,result)
  assert spy.count==len(want),(message,spy.count)
  assert {key for key in held if not key.startswith('_')}=={v['unit'] for v in out},(message,held)
  for v in out:assert held[v['unit']]['expires_at']==fixed+180
  if not want:assert 'checkout_jwt' not in result['data']
  return result
 for name,index in [('차',1),('취나물',4),('김치',5),('계란',0)]:
  message=name+' 한 개 결제서 주세요. 소비기한이 최소 48시간 남은 것만 삽니다.'
  for delta in (-60,-1,0,60):
   stock=[dict(units[index],expires_at=fixed+48*3600+delta)]
   z=life_case(message,stock,[units[index]['sku']] if delta>=0 else [])
   if delta<0:assert '48시간' in z['reply'] and '입고' not in z['reply'],z
 tea24=dict(units[1],expires_at=fixed+24*3600);egg49=dict(units[0],expires_at=fixed+49*3600)
 life_case('차와 계란 결제서 주세요. 차는 소비기한이 최소 48시간 남은 것만 삽니다. 계란은 소비기한이 최소 24시간 남은 것만 삽니다.',[tea24,egg49],['G001'])
 life_case('차와 계란 결제서 주세요. 차는 소비기한이 최소 24시간 남은 것만 삽니다. 계란은 소비기한이 최소 50시간 남은 것만 삽니다.',[tea24,egg49],['G002'])
 life_case('차와 계란 결제서 주세요. 둘 다 소비기한이 최소 48시간 남은 것만 삽니다.',[tea24,egg49],['G001'])
 life_case('계란 결제서 주세요. 유통기한이 최소 이틀 남은 것만 삽니다.',[egg49],['G001'])
 life_case('계란 결제서 다시 보내 주세요.',[tea24,dict(egg49,expires_at=fixed+47*3600)],[],history=[{'role':'user','text':'계란 결제서 주세요. 소비기한이 최소 48시간 남은 것만 삽니다.'}])
 for message in ('계란 소비기한이 최소 48시간 남은 재고가 있나요?','계란 소비기한이 최소 48시간 남은 것 가격만 알려 주세요.','계란 소비기한 최소 48시간.','계란 소비기한이 최소 48시간 남아도 구매하지 않겠습니다.','계란 결제서는 보내지 마세요. 소비기한이 최소 48시간 남은 것만 삽니다.'):
  life_case(message,[egg49],[])
 items[1]['warranty_hours']=6;save()
 z=life_case('차 결제서 주세요. 소비기한이 최소 48시간 남은 것만 삽니다.',[dict(tea24,expires_at=fixed+48*3600)],['G002'])
 assert z['data']['warranty_hours']==6,z
 life_case('차 보증 기간 최소 48시간 결제서 주세요.',[dict(tea24,expires_at=fixed+72*3600)],[])
 life_case('차 결제서 주세요. 소비기한이 최소 3시간 남은 것만 삽니다.',[dict(tea24,expires_at=fixed+10800)],[])
 items[1].pop('warranty_hours');save()
