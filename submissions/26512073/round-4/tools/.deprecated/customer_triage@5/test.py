from logic import answer

def test(run,kit):
 u={'sku':'G90bdeb1e','unit':'u','expires_at':100,'grade':'B','cert':{'cert':{'sku':'G90bdeb1e','unit':'u','expires_at':100,'grade':None}}}
 s={'units':[u]}
 assert '인증서 등급 미기재' in answer(s,{'text':'참치'},0)['reply']
 assert answer(s,{'text':'참치'},100)=={'defer':True}
 assert answer(s,{'text':'참치','data':{'order':'x'}},0)=={'defer':True}
 assert answer(s,{'text':'참치','history':[{}]},0)=={'defer':True}
 u['cert']['cert']['sku']='wrong'
 assert answer(s,{'text':'참치'},0)=={'defer':True}