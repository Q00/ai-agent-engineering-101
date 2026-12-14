def test(run,kit):
 for text,expected in [('빵 재고 알려줘','단팥빵'),('허브차 있나요','유기농 허브차'),('쌀 5kg B등급','새청무 쌀 5kg')]:
  r=run({'text':text},kit);assert expected in r.get('reply',''),(text,r)
 r=run({'text':'세탁세제 있나요'},kit);assert '없습니다' in r.get('reply',''),r
 r=run({'text':'빵 C등급 결제서 주세요','task_id':'c5'},kit);assert r.get('data',{}).get('type')=='결제서' and r['data'].get('grade')=='C',r