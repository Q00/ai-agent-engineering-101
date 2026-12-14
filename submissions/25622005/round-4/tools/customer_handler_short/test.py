def test(run,kit):
 r=run({'text':'새청무 쌀 5kg B등급 결제서 주세요','task_id':'retry-test'},kit);assert r.get('data',{}).get('type')=='결제서';assert r['data'].get('unit')=='rB'
 r=run({'text':'유기농 허브차 재고와 가격 알려주세요'},kit);assert r.get('data',{}).get('unit')=='hB'
