def test(run,kit):
    now=1000000
    g={'total':8000,'now':now,'units':[{'sku':'X','grade':'C','qty':2,'expires_at':now+72*3600}]}
    r=run({'sku':'X','qty':2,'grade':'C','sale_prices':{'C':6000},'min_profit':1000,'quote_snapshot':g},kit)
    assert r['ok'] is True,r
    sh={'total':8000,'now':now,'units':[{'sku':'X','grade':'C','qty':1,'expires_at':now+3600}]}
    assert run({'sku':'X','qty':1,'grade':'C','sale_prices':{'C':6000},'quote_snapshot':sh},kit)['ok'] is False
    th={'total':11900,'now':now,'units':[{'sku':'X','grade':'C','qty':2,'expires_at':now+72*3600}]}
    assert run({'sku':'X','qty':2,'grade':'C','sale_prices':{'C':6000},'quote_snapshot':th},kit)['ok'] is False
    nc={'total':8000,'now':now,'units':[{'sku':'X','grade':'C','qty':2,'expires_at':now+72*3600}]}
    assert run({'sku':'X','qty':2,'sale_prices':{'default':0},'quote_snapshot':nc},kit)['ok'] is False
    ov={'total':8000,'now':now,'units':[{'sku':'X','grade':'C','qty':2,'expires_at':now+72*3600}]}
    assert run({'sku':'X','qty':2,'grade':'C','sale_prices':{'C':6000},'min_profit':1000,'max_units':5,'current_units':4,'quote_snapshot':ov},kit)['ok'] is False
    assert run({'sku':'X','qty':1,'sale_prices':{'default':6000}},kit).get('ok') is not True
