def test(run,kit):
 for q in ('우유','생수','우유 오늘 바로 마실 거예요'):
  r=run({'text':q},kit); assert r['state'] in ('input_required','completed')
  if r['state']=='completed': assert isinstance(r['data']['price'],int) and r['data']['checkout_jwt']
 r=run({'text':'생수 있나요? 예산 1만원'},kit)
 if r['state']=='completed': assert '오늘 바로 드실' not in r['reply']