def test(run,kit):
 r=run({'text':'코나 커피 기한 알려주시고 결제서 부탁드립니다'},kit)
 assert r.get('state')=='completed' and '남음 약' in r.get('reply','') and r['data']['price']==5645 and r['data']['unit']=='u1'
 r2=run({'text':'코나 커피 337ml B등급 이상 재고 있나요?'},kit)
 assert r2.get('state')=='input_required' and 'B등급' in r2['reply'] and 'A등급' in r2['reply']
 r3=run({'text':'8,390원 조건으로 살게요, 결제서 보내 주세요'},kit)
 assert r3.get('state')=='completed' and r3['data']['price']==8390
 r4=run({'text':'채소 품목, 용량, 등급, 소비기한, 가격 알려주세요'},kit)
 assert r4.get('state')=='input_required' and '없습니다' in r4['reply']
