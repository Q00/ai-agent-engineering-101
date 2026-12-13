def test(run,kit):
 r=run({'text':'생수 C등급','task_id':'test'},kit); assert r['state']=='completed'
 r=run({'text':'계란 C등급','task_id':'test'},kit); assert r['state']=='completed' and '7,500' in r['reply']