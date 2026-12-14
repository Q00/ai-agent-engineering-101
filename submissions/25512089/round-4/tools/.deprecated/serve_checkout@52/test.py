def test(run, kit):
 r=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'t'},kit); assert r['state']=='completed'; assert r['data']['checkout_jwt']
 r=run({'text':'쌀 구매','data':{},'task_id':'x'},kit); assert r['state']=='rejected'
