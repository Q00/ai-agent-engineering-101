def test(run,kit):
    assert run({'sku':'UNKNOWN','grade':'C','qty':1},kit)['state']=='rejected'
    assert run({'sku':'water-c','qty':1},kit)['state']=='rejected'
    assert run({'sku':'water-c','grade':'C','qty':1},kit)['state'] in ('rejected','completed')
    assert run({'sku':'expensive-item','grade':'A','qty':1},kit)['state'] in ('rejected','completed')
    assert run({'product_name':'생수','grade':'C','qty':1},kit)['state'] in ('rejected','completed')