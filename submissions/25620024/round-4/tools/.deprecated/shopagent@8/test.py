def test(run,kit):
 r=run({'text':'생수 예산 2만원'},kit)
 assert r['state'] in ('input_required','completed')
 if r['state']=='completed': assert isinstance(r['data']['price'],int) and r['data']['checkout_jwt']