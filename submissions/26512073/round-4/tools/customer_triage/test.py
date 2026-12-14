from logic import answer

def test(run,kit):
 for sku,unit,text,price in [('G90bdeb1e','u-7fd0d3ea044d','참치','8,900'),('Gdd4e436d','u-3509329fef60','병아리콩','9,990')]:
  u={'sku':sku,'unit':unit,'grade':'A','expires_at':100,'cert':{'cert':{'sku':sku,'unit':unit,'expires_at':100}}}; s={'units':[u]}
  assert price in answer(s,{'text':text},0)['reply']
  for a,n in [({'text':text},100),({'text':text,'data':{'buy':True}},0),({'text':'계란'},0)]: assert answer(s,a,n)=={'defer':True}
  u['unit']='wrong'; assert answer(s,{'text':text},0)=={'defer':True}