def test(run,kit):
    a=run({'sku':'G0026722f','execute':False},kit); assert a.get('mode')=='quote_only' or a.get('reason') in ('quote_rejected','non_json_quote')
    b=run({'sku':'G0026722f','execute':True,'mandate_id':'sales-one-unit-20261124-v1','max_tokrw':20},kit); assert b.get('reason') in ('parent_go_or_mandate_required','quote_rejected','non_json_quote','already_reserved','unresolved_liability')
    c=run({'sku':'G0026722f','execute':True,'mandate_id':'bad','max_tokrw':20,'go':True},kit); assert c.get('reason') in ('parent_go_or_mandate_required','quote_rejected','non_json_quote','already_reserved','unresolved_liability')
