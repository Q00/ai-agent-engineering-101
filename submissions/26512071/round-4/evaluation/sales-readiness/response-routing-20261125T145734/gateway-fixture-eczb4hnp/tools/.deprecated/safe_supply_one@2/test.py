def test(run, kit):
    x=run({'sku':'G0026722f','execute':False},kit)
    assert x['mode']=='quote_only'
    y=run({'sku':'G0026722f','execute':True,'mandate_id':'wrong','max_tokrw':20},kit)
    assert y['reason']=='invalid_mandate'
    z=run({'sku':'G0026722f','execute':True,'mandate_id':'sales-one-unit-20261124-v1','max_tokrw':21},kit)
    assert z['reason']=='cap_must_equal_20'
    w=run({'sku':'G0026722f','execute':True,'mandate_id':'sales-one-unit-20261124-v1','max_tokrw':20},kit)
    assert w['reason']=='gas_upper_bound_unverifiable_no_gas_override'
