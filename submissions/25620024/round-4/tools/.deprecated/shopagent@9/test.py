def test(run,kit):
 for q in ('우유','귀리','생수'):
  r=run({'text':q},kit)
  assert r['state'] in ('input_required','completed')
  if r['state']=='completed': assert isinstance(r['data']['price'],int) and r['data']['checkout_jwt']