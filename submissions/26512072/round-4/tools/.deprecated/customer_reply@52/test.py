def test(run,kit):
 import base64,json
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 for text in ['취나물 A·B등급만 주세요. C등급은 안 삽니다.','취나물 C는 싫어요','씻어나온 쌀 5kg C등급이거나 기한이 짧으면 안 사겠습니다.']:
  r=run({'text':text},kit);assert not r.get('defer')
  if r.get('data',{}).get('checkout_jwt'):
   p=json.loads(base64.urlsafe_b64decode(r['data']['checkout_jwt'].split('.')[1]+'==='));assert p.get('cert') and p.get('claim') in ('A','B')
   if '씻어나온' in text:assert p['item']=='G0467ce40'
 for text in ['보성 녹차만 주세요. 둥굴레차는 안 삽니다.','보성 녹차 있소? 둥굴레차는 오늘 기한이 얼마 안 남았다는 글을 봤는데 그건 사지 않겠소.','둥굴레차는 찾던 보성 녹차가 아니고 기한도 두 시간 남았다니 사지 않겠소. 보성 녹차 있으면 알려주시오.']:
  r=run({'text':text},kit);assert not r.get('data',{}).get('checkout_jwt') and '재고가 없습니다' in r['reply']
