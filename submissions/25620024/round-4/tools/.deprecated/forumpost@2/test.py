def test(run,kit):
 r=run({'text':'안녕하세요, 아마-ZONE입니다.','key':'t-test'},kit)
 assert r.get('ok') is True
 assert run({'text':''},kit).get('ok') is False
 assert run({'text':'x'*2001},kit).get('ok') is False
 assert run({'clearance_trial':True},kit).get('ok') is True
