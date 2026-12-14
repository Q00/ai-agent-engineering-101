def test(run,kit):
 r=run({'text':'계란 20구 B등급 결제서 주세요','task_id':'t1'},kit);assert r.get('data',{}).get('grade')=='B'
 r=run({'text':'서명 거절, 다시 발급','task_id':'t1'},kit);assert r.get('data',{}).get('checkout_jwt') and r.get('data',{}).get('grade')=='B'
 r=run({'text':'원두커피와 소이조이 구매','task_id':'t2'},kit);assert r.get('data',{}).get('sku')=='coffee';assert '나머지 품목' in r.get('reply','');assert '0x9fb3' not in r.get('reply','')
