def test(run,kit):
 r=run({'text':'빵 재고 알려줘','task_id':'c1'},kit)
 assert 'B등급 800원' in r.get('reply',''),r
 assert r.get('data',{}).get('type')=='안내'
 r=run({'text':'빵 C등급 결제서 주세요','task_id':'c2'},kit)
 assert r.get('data',{}).get('type')=='결제서',r
 assert r.get('data',{}).get('grade')=='C'
