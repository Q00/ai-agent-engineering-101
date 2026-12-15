def test(run,kit):
 import base64,json
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 for text in ['취나물 A·B등급만 주세요','취나물 C는 싫어요','취나물 B급만','취나물 grade B','취나물 결제서 부탁드려요. 세탁세제도 있으면 알려주세요.','햅쌀 5kg 있어요?']:
  r=run({'text':text},kit);assert not r.get('defer');assert r.get('state')=='input_required'
  if r.get('data',{}).get('checkout_jwt'):
   p=json.loads(base64.urlsafe_b64decode(r['data']['checkout_jwt'].split('.')[1]+'==='));assert p.get('cert') and p.get('claim') in ('A','B','C')
