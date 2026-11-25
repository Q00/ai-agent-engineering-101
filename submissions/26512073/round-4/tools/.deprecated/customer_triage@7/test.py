from logic import answer
def test(run,kit):
 s={'units':[{'sku':'G90bdeb1e','unit':'u','grade':'B','expires_at':100,'cert':{'cert':{'sku':'G90bdeb1e','unit':'u','expires_at':100}}}]}
 assert '8,900' in answer(s,{'text':'참치'},0)['reply']
 assert answer(s,{'text':'계란'},0)=={'defer':True}
 assert answer(s,{'text':'참치'},100)=={'defer':True}