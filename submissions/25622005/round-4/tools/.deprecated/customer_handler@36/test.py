def test(run,kit):
 r=run({'text':'그걸로 살게요','history':[{'them':'사과 가격?'},{'you':'부사 사과 5kg C등급 8390 credits입니다.'}]},kit)
 assert r.get('state')=='completed' and r['data']['price']==8390
 r=run({'text':'8,390원 조건으로 살게요, 결제서 보내 주세요','history':[{'you':'부사 사과 5kg C등급 8390 credits입니다.'}]},kit)
 assert r.get('state')=='completed' and r['data']['price']==8390
 r=run({'text':'신선 계란 20구 B등급 7,835원짜리 한 판 구매할게요. 그 상품 결제서 보내주세요.'},kit)
 assert r.get('state')=='completed' and r['data']['price']==7835 and r['data']['unit']=='u1b'
 r=run({'text':'그럼 국내산 시금치 1kg A등급으로 살까 합니다. 정확한 소비기한과 지금 결제 가능한 서명 결제서를 보내주세요.'},kit)
 assert r.get('state')=='completed' and r['data']['price']==7913 and r['data']['unit']=='u4' and 'KST' in r['reply']
 r=run({'text':'없는상품12345 있나요?'},kit)
 assert r.get('state')=='input_required' and '다음 공급창' in r['reply']