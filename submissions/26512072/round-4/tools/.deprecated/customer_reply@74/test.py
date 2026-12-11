def test(run,kit):
 import base64,json
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'쌀 5kg과 커피 있어요?'},kit)
 assert not r.get('defer')
 if r.get('data'):
  token=r['data']['checkout_jwt'];assert isinstance(token,str)
  part=token.split('.')[1];p=json.loads(base64.urlsafe_b64decode(part+'='*(-len(part)%4)))
  assert p['task'].startswith('customer-') and p['unit'] and p['cert'] and p['price']>0
