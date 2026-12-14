def test(run,kit):
 r=run({'text':'우유 있나요? 예산 2만원'},kit)
 assert r['state'] in ('input_required','completed')
 assert r['reply']
 if r['state']=='completed': assert r['data']['checkout_jwt'] and r['data']['warranty_hours']==0
