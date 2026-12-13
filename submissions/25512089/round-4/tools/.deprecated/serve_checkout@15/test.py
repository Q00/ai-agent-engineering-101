def test(run,kit):
 assert run({'sku':'UNKNOWN','qty':1},kit)['state']=='rejected'
 assert run({'sku':'water-c','grade':'C','qty':1},kit)['state'] in ('rejected','completed')
 assert run({'sku':'expensive-item','qty':1},kit)['state'] in ('rejected','completed')