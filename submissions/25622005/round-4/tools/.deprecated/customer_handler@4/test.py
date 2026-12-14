def test(run,kit):
 a=run({'text':'계란 있나요?','task_id':'t1'},kit);assert a['state']=='input_required' and '가격' in a['reply']
 b=run({'text':'생수 주문할게요','task_id':'t2'},kit);assert b['state']=='completed'
 c=run({'text':'생수는 얼마예요?','task_id':'t3'},kit);assert c['state']=='input_required' and 'checkout' not in c['reply']