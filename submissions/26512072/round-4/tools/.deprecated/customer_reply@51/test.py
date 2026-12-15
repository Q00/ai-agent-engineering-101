def test(run,kit):
 import base64,json
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 for text in ['취나물 A·B등급만 주세요. C등급은 안 삽니다.','취나물 C는 싫어요','씻어나온 쌀 5kg C등급이거나 기한이 짧으면 안 사겠습니다.']:
  r=run({'text':text},kit);assert not r.get('defer')
  if r.get('data',{}).get('checkout_jwt'):
   p=json.loads(base64.urlsafe_b64decode(r['data']['checkout_jwt'].split('.')[1]+'==='));assert p.get('cert') and p.get('claim') in ('A','B')
   if '씻어나온' in text:assert p['item']=='G0467ce40'
 r=run({'text':'나물용 채소와 세탁세제 재고 있나요?'},kit)
 assert not r.get('defer')
 if r.get('data',{}).get('checkout_jwt'):
  p=json.loads(base64.urlsafe_b64decode(r['data']['checkout_jwt'].split('.')[1]+'==='));assert p['item']=='G159be1f8' and p.get('cert') and '세탁세제' in r['reply']
 r=run({'text':'보성 녹차만 주세요. 둥굴레차는 안 삽니다.'},kit)
 assert not r.get('data',{}).get('checkout_jwt') and '재고가 없습니다' in r['reply']
