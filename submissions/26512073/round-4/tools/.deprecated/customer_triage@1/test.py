from logic import answer

def test(run,kit):
 assert answer({'units':[]},{'text':'재고 문의'})['state']=='input_required'
 assert answer({'units':[{}]}, {})=={'defer':True}
 assert answer({'units':[]},{'data':{'sku':'s'}})=={'defer':True}