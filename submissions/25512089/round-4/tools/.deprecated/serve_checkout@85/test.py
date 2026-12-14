def test(run,kit):
 r=run({'text':'생수 C등급 1개 구매','task_id':'t'},kit); assert r['state']=='completed'
 assert run({'text':'생수 C등급 2개 구매','task_id':'q'},kit)['state']=='rejected'
 assert run({'text':'생수 C등급 1개 가격 1000','task_id':'p'},kit)['state']=='rejected'
 assert run({'data':{'sku':'G00b8acf0','grade':'Z','quantity':1},'task_id':'b'},kit)['state']=='rejected'
