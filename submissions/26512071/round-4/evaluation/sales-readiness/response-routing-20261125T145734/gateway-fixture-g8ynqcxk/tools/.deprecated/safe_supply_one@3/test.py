def test(run,kit):
 a=run({'sku':'G0026722f','execute':False},kit); assert a.get('mode')=='quote_only'
 b=run({'sku':'G0026722f','execute':True,'mandate_id':'sales-one-unit-20261124-v1','max_tokrw':20},kit); assert b['reason']=='parent_go_required' or b.get('reason')=='quote_rejected'
 c=run({'sku':'G0026722f','execute':True,'mandate_id':'bad','max_tokrw':20,'go':True},kit); assert c.get('reason') in ('mandate_or_cap_invalid','quote_rejected')
