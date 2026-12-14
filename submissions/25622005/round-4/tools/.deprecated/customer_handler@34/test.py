def test(run,kit):
 r=run({'text':'그걸로 살게요','history':[{'them':'사과 가격?'},{'you':'부사 사과 5kg C등급 8390 credits입니다.'}]},kit)
 assert r.get('state')=='completed'
 r=run({'text':'8,390원 조건으로 살게요, 결제서 보내 주세요','history':[{'you':'부사 사과 5kg C등급 8390 credits입니다.'}]},kit)
 assert r.get('state')=='completed'