def test(run,kit):
 r=run({'text':'추천해 주세요'},kit); assert r.get('defer') is True
 r=run({'data':{'sku':'A123','budget':-1}},kit); assert r.get('state')=='input_required'
