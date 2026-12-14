def test(run,kit):
 r=run({'data':{'sku':'bad','grade':'B','qty':1}},kit);assert r['state']=='rejected'
