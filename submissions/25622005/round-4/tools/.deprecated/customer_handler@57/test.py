def test(run,kit):
 r=run({'text':'계란 20구 B등급 결제서 주세요','task_id':'t1'},kit);assert r.get('data',{}).get('grade')=='B'
 r=run({'text':'서명 거절, 다시 발급','task_id':'t1'},kit);assert r.get('data',{}).get('checkout_jwt') and r.get('data',{}).get('grade')=='B'
 r=run({'text':'원두커피와 소이조이 구매','task_id':'t2'},kit);assert r.get('data',{}).get('sku')=='coffee';assert '나머지 품목' in r.get('reply','');assert '0x9fb3' not in r.get('reply','')
 for text in ['둥굴레차 알려줘','빵 소량 재고와 가격 문의','A등급 기한 넉넉한 빵 결제서 주세요']:
  r=run({'text':text,'task_id':'guard-'+text},kit);assert not r.get('data'),(text,r)
