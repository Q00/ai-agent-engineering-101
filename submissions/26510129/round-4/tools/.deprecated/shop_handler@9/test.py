def test(run,kit):
 for text in ['안녕하세요, 지금 뭐 팔아요?','현재 판매 중인 상품과 가격을 알려주세요.','계란 있나요','우유를 사고 싶어요','쌀과 소고기 주세요']:
  r=run({'text':text,'task_id':'test-'+text},kit);assert r['state']=='completed' and r['reply']
  if 'data' in r: assert r['data']['checkout_jwt']==r['data']['checkout_jwts'][0]
 assert run({'text':'고장 환불 요청'},kit)=={'defer':True}
