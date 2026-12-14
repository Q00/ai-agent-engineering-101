def test(run,kit):
 cases=[('둥굴레차나 허브차 재고와 가격','유기농 허브차 삼각티백 모음'),('허브차 있나요','유기농 허브차 삼각티백 모음'),('새청무 쌀 5kg B등급 가격','새청무 쌀 5kg'),('빵 재고 알려줘','빵'),('허브차 B등급 결제서 주세요','유기농 허브차 삼각티백 모음')]
 for i,(text,name) in enumerate(cases):
  r=run({'text':text,'task_id':f't{i}'},kit)
  assert name in r.get('reply',''),(text,r)
  assert r.get('data',{}).get('item_name')==name,(text,r)
