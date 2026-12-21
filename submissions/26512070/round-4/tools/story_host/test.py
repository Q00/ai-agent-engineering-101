import time,uuid

def test(run,kit):
 estimates={'G0746760c':[['B',2000]],'G3c4127d8':[['B',5000]]}
 reservation_unit='owner-'+uuid.uuid4().hex
 reservation_sku='sku-'+uuid.uuid4().hex
 inventory={'units':[{'unit':reservation_unit,'sku':reservation_sku,'name':'예약차','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]}
 first=run({'task_id':'first-'+uuid.uuid4().hex,'claimed_from':'손님-1234','data':{'sku':reservation_sku},'_inventory':inventory},kit)
 assert first['state']=='completed'
 repeat=run({'task_id':'repeat-'+uuid.uuid4().hex,'claimed_from':'손님-1234','text':'결제서 주세요','data':{'sku':reservation_sku},'_inventory':inventory},kit)
 assert repeat['state']=='input_required' and '기존 대화' in repeat['reply'] and not repeat.get('data')
 for text,value in [('둥굴레차 있나요?',2000),('백미 2kg 있나요?',5000),('쌀2kg 있나요?',5000),('햅쌀 2kg 있나요?',5000)]:
  r=run({'task_id':'estimate-'+uuid.uuid4().hex,'text':text,'_inventory':{'units':[]},'_estimate_rows':estimates},kit)
  assert '중간값은 약 '+str(value) in r['reply'] and '예상가일 뿐' in r['reply']
  assert '주문 확정' not in r['reply'] and '다른 가게' in r['reply']
 missing=run({'task_id':'missing-'+uuid.uuid4().hex,'data':{'sku':'missing-sku'},'_inventory':{'units':[]}},kit)
 assert '주문 확정' not in missing['reply'] and '다른 가게' in missing['reply']
 pending=run({'task_id':'pending-'+uuid.uuid4().hex,'text':'쌀 2kg 1개 주문 확정'},kit)
 assert pending['state']=='completed' and '쌀 2kg 1개' in pending['reply'] and pending.get('wake')
 unclear=run({'task_id':'unclear-'+uuid.uuid4().hex,'text':'주문 확정'},kit)
 assert unclear['state']=='input_required' and '수량' in unclear['reply']
 inv={'units':[{'unit':'identity-'+uuid.uuid4().hex,'sku':'identity-'+uuid.uuid4().hex,'name':'차','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]}
 rr={'regulars':{'kcwarni-mart':{'notes':'김진자-7fe0'},'김진자-7fe0':{'name':'김진자-7fe0'}}}
 result=run({'task_id':'identity-'+uuid.uuid4().hex,'claimed_from':'김진자-7fe0','data':{'sku':inv['units'][0]['sku']},'_inventory':inv,'_regulars':rr},kit)
 assert result['state']=='completed' and '김진자님' in result['reply'] and 'kcwarni-mart님' not in result['reply']
 tea={'units':[{'unit':'tea-'+uuid.uuid4().hex,'sku':'tea-'+uuid.uuid4().hex,'name':'동서 둥굴레차 50T','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]}
 check=run({'task_id':'stock-'+uuid.uuid4().hex,'text':'둥굴레차, 아직 실제 재고 있나요?','_inventory':tea},kit)
 assert check['state']=='completed' and '아직 실제 재고 없음' not in check['reply'] and check['data']['sig_seller']
 fruit=run({'task_id':'fruit-'+uuid.uuid4().hex,'text':'더 작은 양으로 살 수 있는 과일 있나요?','_inventory':{'units':[{'unit':'fruit-water-'+uuid.uuid4().hex,'sku':'fruit-water-'+uuid.uuid4().hex,'name':'생수 2L','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]}},kit)
 assert fruit['state']!='completed' and '과일 재고가 없어요' in fruit['reply'] and '수은(는)' not in fruit['reply']
 attr=run({'task_id':'attr-'+uuid.uuid4().hex,'text':'김치와 세탁세제 있나요? 상품명·용량·등급·소비기한·가격 알려주세요','_inventory':{'units':[{'unit':'attr-'+uuid.uuid4().hex,'sku':'attr-'+uuid.uuid4().hex,'name':'생수 2L','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]}},kit)
 assert attr['state']!='completed' and '용량은(는) 없어요' not in attr['reply'] and '김치 없음' in attr['reply'] and '세탁세제 없음' in attr['reply']
 rice_tea={'units':[{'unit':'rt-'+uuid.uuid4().hex,'sku':'rt-'+uuid.uuid4().hex,'name':'동서 둥굴레차 50T','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000},{'unit':'rr-'+uuid.uuid4().hex,'sku':'rr-'+uuid.uuid4().hex,'name':'햅쌀 백미 2kg','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]}
 multi=run({'task_id':'multi-'+uuid.uuid4().hex,'text':'햅쌀 백미 2kg와 동서 둥굴레차 50T, 각각 등급·가격·남은 기한을 알려주세요','_inventory':rice_tea},kit)
 assert multi['state']=='completed' and multi['data']['sig_seller'] and '하나씩 따로 요청해 주세요' in multi['reply'] and '햅쌀 백미 2kg' in multi['reply'] and '동서 둥굴레차 50T' in multi['reply'] and '각각 등급 없음' not in multi['reply'] and '남은 기한을 알려 없음' not in multi['reply']
 detergent=run({'task_id':'detergent-'+uuid.uuid4().hex,'text':'생수, 대용량 세제 있나요?','_inventory':{'units':[{'unit':'dw-'+uuid.uuid4().hex,'sku':'dw-'+uuid.uuid4().hex,'name':'생수 2L','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]}},kit)
 assert detergent['state']=='completed' and '대용량 세제 없음' in detergent['reply']
 fruit_inv={'units':[{'unit':'apple-'+uuid.uuid4().hex,'sku':'apple-'+uuid.uuid4().hex,'name':'사과','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]}
 fruit_pair=run({'task_id':'fruit-pair-'+uuid.uuid4().hex,'text':'사과, 바나나 있나요?','_inventory':fruit_inv},kit)
 assert fruit_pair['state']=='completed' and '바나나 없음' in fruit_pair['reply'] and '바나 없음' not in fruit_pair['reply']
 water_combo={'units':[{'unit':'combo-'+uuid.uuid4().hex,'sku':'combo-'+uuid.uuid4().hex,'name':'생수 2L','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]}
 combo=run({'task_id':'combo-'+uuid.uuid4().hex,'text':'생수이나 작업복용 세탁세제, 제습기 중 실제 판매 재고가 있는 게 있나요?','_inventory':water_combo},kit)
 assert combo['state']=='completed' and '작업복용 세탁세제 없음' in combo['reply'] and '제습기 없음' in combo['reply']
 toilet={'units':[{'unit':'tissue-'+uuid.uuid4().hex,'sku':'tissue-'+uuid.uuid4().hex,'name':'크리넥스 24롤','grade':'C','kind':'goods','cost':1000}]}
 tr=run({'task_id':'toilet-'+uuid.uuid4().hex,'text':'휴지나 물티슈 있나요?','_inventory':toilet},kit)
 assert tr['state']=='completed' and tr['data']['item']==toilet['units'][0]['sku'] and tr['data']['sig_seller']
 s='sku-'+uuid.uuid4().hex;unit='u-'+uuid.uuid4().hex;task='t-'+uuid.uuid4().hex
 inv={'units':[{'unit':unit,'sku':s,'name':'둥굴레차','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1282}]}
 a={'task_id':task,'text':'둥굴레차 C등급 1,782크레딧','_inventory':inv}
 r=run(a,kit);assert r['state']=='completed' and r['data'].get('checkout_jwt') and r['data']['price']==1782 and r['data']['claim']=='C'
 assert run(a,kit)['data']['unit']==unit
 waiting=run({'task_id':'waiting-'+task,'data':{'sku':s},'_inventory':inv},kit)
 assert waiting['state']=='input_required' and '결제 대기' in waiting['reply'] and '분 뒤' in waiting['reply'] and not waiting.get('data')
 b=run({'task_id':'new-'+task,'text':'둥굴레차 결제서','data':{'original_task':task},'_inventory':inv},kit);assert b['data']['task']==task
 c=run({'task_id':'other-'+task,'text':'둥굴레차 B등급','_inventory':inv},kit);assert c['state']=='input_required'
 s2='sku-'+uuid.uuid4().hex;unit2='u-'+uuid.uuid4().hex;task2='t-'+uuid.uuid4().hex
 inv2={'units':[{'unit':unit2,'sku':s2,'name':'취나물','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1282}]}
 d=run({'task_id':task2,'text':'취나물 있나요? 조건 괜찮으면 결제서 부탁해요','_inventory':inv2},kit)
 assert d['state']=='completed' and d['data']['item']==s2 and d['data']['claim']=='C' and d['data']['task']==task2
 s3='sku-'+uuid.uuid4().hex; t3='t-'+uuid.uuid4().hex
 cheap='cheap-'+uuid.uuid4().hex; expensive='expensive-'+uuid.uuid4().hex
 units=[{'unit':expensive,'sku':s3,'name':'시험차','grade':'B','kind':'food','expires_at':time.time()+10000,'cost':3000},{'unit':cheap,'sku':s3,'name':'시험차','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]
 r=run({'task_id':t3,'data':{'sku':s3},'_inventory':{'units':units}},kit)
 assert r['state']=='completed' and r['data']['unit']==cheap and r['data']['price']==1500
 r=run({'task_id':'next-'+t3,'data':{'acceptable':[s3]},'_inventory':{'units':units}},kit)
 assert r['state']=='completed' and r['data']['unit']==expensive
 s4='sku-'+uuid.uuid4().hex; s5='sku-'+uuid.uuid4().hex; u4='u-'+uuid.uuid4().hex; u5='u-'+uuid.uuid4().hex
 inv3={'units':[{'unit':u4,'sku':s4,'name':'시험 둥굴레차','category':'커피/차','grade':'B','kind':'food','expires_at':time.time()+10000,'cost':1000},{'unit':u5,'sku':s5,'name':'시험 허브차','category':'커피/차','grade':'C','kind':'food','expires_at':time.time()+11000,'cost':1000}]}
 first=run({'task_id':'reserve-'+uuid.uuid4().hex,'data':{'sku':s4},'_inventory':inv3},kit)
 assert first['state']=='completed' and first['data']['unit']==u4
 second=run({'task_id':'category-'+uuid.uuid4().hex,'text':'따뜻한 차 있나요?','_inventory':inv3},kit)
 assert second['state']=='completed' and second['data']['unit']==u5 and second['data']['item']==s5
 s6='sku-'+uuid.uuid4().hex; ub='b-'+uuid.uuid4().hex; uc='c-'+uuid.uuid4().hex
 inv4={'units':[{'unit':ub,'sku':s6,'name':'시험 둥굴레차','category':'커피/차','grade':'B','kind':'food','expires_at':time.time()+12000,'cost':3000},{'unit':uc,'sku':s6,'name':'시험 둥굴레차','category':'커피/차','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]}
 third=run({'task_id':'category-'+uuid.uuid4().hex,'text':'따뜻한 차 있나요?','_inventory':inv4},kit)
 assert third['state']=='completed' and third['data']['unit']==ub and third['data']['claim']=='B'
 water={'units':[{'unit':'water-'+uuid.uuid4().hex,'sku':'water-'+uuid.uuid4().hex,'name':'생수 2L','category':'식품/생수','grade':'B','kind':'food','expires_at':time.time()+10000,'cost':1000}]}
 bad=run({'task_id':'bad-'+uuid.uuid4().hex,'text':'고춧가루와 짬뽕양념 있나요?','_inventory':water},kit)
 assert bad['state']!='completed' or not bad.get('data',{}).get('sig_seller')
 mixedwater={'units':[dict(water['units'][0],unit='mixed-'+uuid.uuid4().hex)]}
 mixed=run({'task_id':'mixed-'+uuid.uuid4().hex,'text':'세탁세제, 치약, 칫솔, 생수 있나요? 없으면 없다고 알려주세요','_inventory':mixedwater},kit)
 assert mixed['state']=='completed' and mixed['data']['item']==mixedwater['units'][0]['sku'] and all(x+' 없음' in mixed['reply'] for x in ('세탁세제','치약','칫솔'))
 mixed2=run({'task_id':'mixed2-'+uuid.uuid4().hex,'text':'노트, 고춧가루, 생수 있나요?','_inventory':{'units':[dict(water['units'][0],unit='mixed2-'+uuid.uuid4().hex)]}},kit)
 assert mixed2['state']=='completed' and '노트 없음' in mixed2['reply'] and '고춧가루 없음' in mixed2['reply']
 rice={'units':[{'unit':'rice-'+uuid.uuid4().hex,'sku':'rice-'+uuid.uuid4().hex,'name':'쌀 2kg','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]}
 rr=run({'task_id':'rice-'+uuid.uuid4().hex,'text':'5kg 쌀 등급, 남은 소비기한, 가격을 알려주시고','_inventory':rice},kit)
 assert not rr.get('data',{}).get('sig_seller') and '남은 소비기한 없음' not in rr['reply']
 category_rice={'units':[dict(rice['units'][0],unit='catrice-'+uuid.uuid4().hex,category='식품/곡물')]}
 cr=run({'task_id':'catrice-'+uuid.uuid4().hex,'text':'5kg 곡물 있나요?','_inventory':category_rice},kit)
 assert not cr.get('data',{}).get('sig_seller')
 dupsku='dup-'+uuid.uuid4().hex
 dup={'units':[{'unit':'dupunit-'+uuid.uuid4().hex,'sku':dupsku,'name':'유기농 허브차','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000} for _ in range(2)]}
 response=run({'task_id':'missing-'+uuid.uuid4().hex,'text':'떡볶이 있나요?','_inventory':dup},kit)
 assert response['state']=='input_required' and response['reply'].count('유기농 허브차')==1

