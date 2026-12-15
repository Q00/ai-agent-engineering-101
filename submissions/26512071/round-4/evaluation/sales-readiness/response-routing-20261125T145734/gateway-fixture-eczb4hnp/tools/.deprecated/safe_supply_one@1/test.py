def test(run, kit):
    x=run({'sku':'G0026722f','execute':False}, kit)
    assert x['mode']=='quote_only'
    y=run({'sku':'G0026722f','execute':True,'mandate_id':'test','max_tokrw':0.001}, kit)
    assert y['ok'] is False
    assert y['reason'] in ('cap_exceeded','missing_credit_wei','invalid_quote','pay_value_mismatch')