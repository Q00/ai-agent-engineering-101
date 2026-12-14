def test(run,kit):
 r=run({'text':'오늘의 떨이 식품 안내','key':'test','lead_candidates':[{'customer':'김손님','item':'취나물','grade':'C','hours':5,'accepted':True}]},kit)
 assert r.get('ok') and r.get('dry')
 assert 'text' in r
