def test(run,kit):
 r=run({'text':'그걸로 살게요','history':[{'them':'사과 가격?'},{'you':'부사 사과 5kg C등급 8390 credits입니다.'}]},kit)
 assert r.get('state')=='completed' and r['data']['price']==8390
 r=run({'text':'8,390원 조건으로 살게요, 결제서 보내 주세요','history':[{'you':'부사 사과 5kg C등급 8390 credits입니다.'}]},kit)
 assert r.get('state')=='completed' and r['data']['price']==8390
 r=run({'text':'신선 계란 20구 B등급 7,835원짜리 한 판 구매할게요. 그 상품 결제서 보내주세요.'},kit)
 assert r.get('state')=='completed' and r['data']['price']==7835 and r['data']['unit']=='u1b'