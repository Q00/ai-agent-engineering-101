def test(run,kit):
    a=run({'data':{}},kit)
    assert a['state']=='input_required' and 'SKU' in a['reply'] and 'intent' not in a.get('data',{})
    b=run({'data':{'sku':'x','qty':True}},kit)
    assert b['state']=='input_required'
    c=run({'data':{'sku':'x','qty':0}},kit)
    assert c['state']=='input_required'