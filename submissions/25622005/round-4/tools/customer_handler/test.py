def test(run,kit):
 a=run({'text':'안녕하세요, 계란 있나요?','task_id':'t1'},kit)
 assert a['state']=='completed' and a['data']['unit']=='E1'
 b=run({'text':'안녕하세요, 생수 있나요?','task_id':'t2'},kit)
 c=run({'text':'생수 있나요?','task_id':'t3'},kit)
 assert b['data']['unit']!=c['data']['unit']
 d=run({'text':'무엇이 있나요?','task_id':'t4'},kit)
 assert d['state']=='input_required' and '현재 재고' in d['reply']
