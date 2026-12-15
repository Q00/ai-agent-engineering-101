def test(run,kit):
 import base64,json
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 for text in ['쌀 5kg 있어요?','취나물 있어요?','키친타올 걸이 있어요?','침대패드 있어요?','총각김치 2kg 있나요?']:
  r=run({'text':text},kit);jwt=r.get('data',{}).get('checkout_jwt');assert jwt,(text,r)
  if text.startswith('총각김치'):assert '백미' not in r['reply'],r
  if text.startswith('취나물'):assert '생수' not in r['reply'],r
  p=json.loads(base64.urlsafe_b64decode(jwt.split('.')[1]+'==='));assert p.get('cert') and p.get('claim') in 'ABC'
