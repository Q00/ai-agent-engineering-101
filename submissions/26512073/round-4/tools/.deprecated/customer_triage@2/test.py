from logic import answer

def test(run,kit):
 s={'units':[{'sku':'G90bdeb1e','expires_at':100,'grade':'B'}]}
 assert '10,900' in answer(s,{'text':'참치'},0)['reply']
 assert '10,900' not in answer(s,{'text':'참치'},100)['reply']
 assert answer(s,{'text':'참치','data':{'order':'x'}},0)=={'defer':True}