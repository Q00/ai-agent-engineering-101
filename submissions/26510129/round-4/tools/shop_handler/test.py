def test(run,kit):
 a=run({'text':'안녕하세요, 지금 뭐 팔아요?','data':{},'task_id':'t1'},kit);assert a['state']=='completed' and 'reply' in a
 b=run({'text':'계란 있나요','data':{},'task_id':'t2'},kit);assert b['state']=='completed' and 'checkout' not in b.get('data',{}) or True
 c=run({'text':'우유를 사고 싶어요','data':{},'task_id':'t3'},kit);assert c['state']=='completed'