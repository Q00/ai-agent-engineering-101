def test(run,kit):
 import base64,json
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'새청무 있어요?'},kit)
 if r.get('data'):
  token=r['data']['checkout_jwt'];assert isinstance(token,str)
  p=json.loads(base64.urlsafe_b64decode(token.split('.')[1]+'='*(-len(token.split('.')[1])%4)))
  assert p['task'].startswith('customer-') and p['unit'] and p['cert'] and p['price']>0
  if p['item']=='G08f8a849' and p['claim']=='C':assert p['price']==11900
