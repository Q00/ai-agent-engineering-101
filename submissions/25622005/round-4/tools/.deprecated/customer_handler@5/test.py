def test(run,kit):
 a=run({'text':'계란 있나요?','task_id':'a'},kit); assert a['state']=='input_required' and '가격' in a['reply']
 b=run({'text':'생수는 얼마예요?','task_id':'b'},kit); assert b['state']=='input_required' and 'checkout' not in b['reply']
 c=run({'text':'생수 B등급 주문할게요','task_id':'c'},kit); assert c['state']=='completed' and c['data']['claim']=='B'
 d=run({'text':'생수 할인해 주세요','task_id':'d'},kit); assert d.get('defer') is True