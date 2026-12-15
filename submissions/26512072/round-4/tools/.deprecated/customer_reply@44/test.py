def test(run,kit):
 import base64,json
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 assert run({'text':'소량 신선 채소 있습니까?'},kit)=={'defer':True}
 for text in ['취나물 A·B등급만 주세요. C는 거절합니다','취나물 C는 싫어요','취나물 B급만','취나물 grade B']:
  assert run({'text':text},kit)=={'defer':True}
 assert run({'text':'다음','history':[{'them':'취나물 A등급만'}]},kit)=={'defer':True}
 for text in ['쌀 5kg 있어요?','취나물 있어요?','키친타올 걸이 있어요?','침대패드 있어요?','총각김치 2kg 있나요?','새청무 5kg, 둥굴레차, 취나물 가격','연두부와 취나물, 키친타올 걸이']:
  r=run({'text':text},kit);jwt=r.get('data',{}).get('checkout_jwt');assert jwt,(text,r)
  if text.startswith('총각김치'):assert '백미' not in r['reply'],r
  if text.startswith('취나물'):assert '생수' not in r['reply'],r
  if text.startswith('새청무'):assert all(x in r['reply'] for x in ['새청무','둥굴레차','취나물']),r
  if text.startswith('연두부'):assert all(x in r['reply'] for x in ['연두부','취나물','걸이']),r
  p=json.loads(base64.urlsafe_b64decode(jwt.split('.')[1]+'==='));assert p.get('cert') and p.get('claim') in 'ABC'
