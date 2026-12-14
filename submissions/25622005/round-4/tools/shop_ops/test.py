def test(run, kit):
    x=run({'op':'catalog'},kit); assert isinstance(x,(dict,list))
    y=run({'op':'supply','sku':'test','qty':6},kit); assert y.get('error')
    z=run({'op':'inventory'},kit); assert isinstance(z,dict) and 'units' in z
    if z['units']: assert 'cert' not in z['units'][0]
