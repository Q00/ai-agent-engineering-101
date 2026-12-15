def test(run,kit):
 import base64,json
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 for text in ['취나물 A·B등급만 주세요. C등급은 안 삽니다.','취나물 C는 싫어요','햅쌀 5kg B등급 결제서 주세요']:
  r=run({'text':text},kit);assert not r.get('defer')
  if r.get('data',{}).get('checkout_jwt'):
   p=json.loads(base64.urlsafe_b64decode(r['data']['checkout_jwt'].split('.')[1]+'==='));assert p.get('cert') and p.get('claim') in ('A','B')
