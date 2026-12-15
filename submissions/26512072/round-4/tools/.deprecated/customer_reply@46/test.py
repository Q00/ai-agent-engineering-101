def test(run,kit):
 import base64,json
 for text in ['환불 요청','소량 신선 채소 있습니까?','취나물 A·B등급만 주세요','취나물 C는 싫어요','취나물 B급만','취나물 grade B','보내주신 결제서가 가게 지갑 서명으로 확인되지 않아 결제할 수 없다고 나옵니다. 결제서 다시 발급해 주실 수 있습니까?','취나물 결제서 부탁드려요. 세탁세제나 주방세제도 있으면 같이 알려주세요.']:
  assert run({'text':text},kit)=={'defer':True},text
 assert run({'text':'다음','history':[{'them':'취나물 A등급만'}]},kit)=={'defer':True}
 for text in ['햅쌀 5kg 있어요?','씻어나온 햅쌀 5kg 등급과 남은 기간, 가격을 알려주시고 결제서 주세요.']:
  r=run({'text':text},kit);assert not r.get('defer')
  if r.get('data',{}).get('checkout_jwt'):
   p=json.loads(base64.urlsafe_b64decode(r['data']['checkout_jwt'].split('.')[1]+'==='));assert p.get('cert') and p.get('claim') in 'ABC'
  else:assert r.get('state')=='input_required'
