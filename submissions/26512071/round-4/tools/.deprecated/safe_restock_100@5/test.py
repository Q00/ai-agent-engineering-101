def test(run,kit):
 assert run({},kit)['reason']=='testing'
 assert run({'sku':'bad','qty':1,'execute':False,'expected_resale_credits':1,'gas_reserve_credits':0},kit)['reason']=='testing'
