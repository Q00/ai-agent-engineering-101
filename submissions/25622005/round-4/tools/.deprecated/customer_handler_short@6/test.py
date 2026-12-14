def test(run,kit):
 r=run({'text':'새청무 쌀 5kg B등급 결제서 주세요','task_id':'retry-test'},kit);assert r.get('data',{}).get('type')=='결제서',r
 r=run({'text':'서명이 맞지 않아 거절됐어요','task_id':'retry-test'},kit);assert r.get('data',{}).get('type')=='결제서' and r.get('data',{}).get('unit')=='rB',r
 assert run({'text':'세탁세제 있나요'},kit).get('reply','').find('없습니다')>=0