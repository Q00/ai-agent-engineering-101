def test(run,kit):
 a=run({'text':'건다시마 재고와 가격 알려주세요, 없으면 다른 상품','task_id':'test-kelp'},kit);assert '이전 가격' not in a.get('reply','') and '다르다고' not in a.get('reply','')
 b=run({'text':'계란 가격 알려주세요','task_id':'test-egg'},kit);assert '이전 가격' not in b.get('reply','') and '다르다고' not in b.get('reply','')
 c=run({'text':'쌀 5kg 11,925원으로 부탁','task_id':'test-rice'},kit);assert '가격' in c.get('reply','') and not c.get('data')
 d=run({'text':'가격이 다릅니다 12,000원','task_id':'test-objection'},kit);assert '발급하지 않겠습니다' in d.get('reply','') and not d.get('data')
 e=run({'text':'둥굴레차 재고와 가격 알려주세요','task_id':'test-dunggul'},kit);assert '확인하지 못했습니다' not in e.get('reply','') and 'B등급' in e.get('reply','') and 'A등급' in e.get('reply','')
