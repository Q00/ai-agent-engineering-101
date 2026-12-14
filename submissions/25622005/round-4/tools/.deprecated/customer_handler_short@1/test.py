def test(run,kit):
 r=run({'text':'새청무 쌀 5kg B등급으로 결제서 주세요','task_id':'test1'},kit)
 assert isinstance(r,dict) and 'reply' in r