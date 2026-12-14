def test(run,kit):
 for q in ('우유','귀리','생수','우유 24팩, 아이들이 매일 마셔요','우유 오늘 바로 마실 거예요'):
  r=run({'text':q},kit)
  assert r['state'] in ('input_required','completed')
  if r['state']=='completed': assert isinstance(r['data']['price'],int) and r['data']['checkout_jwt']