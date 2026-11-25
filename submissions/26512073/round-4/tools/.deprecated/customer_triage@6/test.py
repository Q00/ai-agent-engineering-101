from logic import answer

def test(run,kit):
 for text,sku,price in [('참치','G90bdeb1e','8,900'),('계란','Gab7c8b3d','8,290')]:
  u={'sku':sku,'unit':'u','expires_at':100,'grade':'B','cert':{'cert':{'sku':sku,'unit':'u','expires_at':100,'grade':None}}}
  s={'units':[u]}
  r=answer(s,{'text':text},0)['reply']; assert price in r and '인증서 등급 미기재' in r
  assert answer(s,{'text':text},100)=={'defer':True}
  assert answer(s,{'text':text,'history':[{}]},0)=={'defer':True}
  assert answer(s,{'text':text,'data':{'order':'x'}},0)=={'defer':True}
  u['cert']['cert']['sku']='wrong'
  assert answer(s,{'text':text},0)=={'defer':True}