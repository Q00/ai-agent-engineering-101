def test(run,kit):
    now=1000000
    unit={'sku':'X','grade':'C','qty':2,'expires_at':now+72*3600}
    snap={'total':8000,'now':now,'units':[unit],'inventory':{'units':[]}}
    a={'sku':'X','qty':2,'grade':'C','sale_prices':{'C':6000},'min_profit':1000,'quote_snapshot':snap}
    r=run(a,kit);assert r['ok'] and r['plan']['profit']==3140,r
    for change,error in [({'grade':'B'},'quote_sku_or_grade_mismatch'),({'sku':'Y'},'quote_sku_or_grade_mismatch'),({'qty':1},'quote_quantity_mismatch'),({'max_total':7999},'quote_above_cap'),({'execute':True},'snapshot_execution_forbidden')]:
        r=run(dict(a,**change),kit);assert not r['ok'] and r['error']==error,r
    def check(changed): return run(dict(a,quote_snapshot=dict(snap,**changed)),kit)
    assert check({'inventory':{}})['error']=='inventory_unverified'
    assert check({'inventory':{'units':[{'sku':'X','unit':'u'}]}})['ok']
    assert not run(dict(a,max_sku_units=1),kit)['ok']
    assert check({'units':[dict(unit,expires_at=None)]})['error']=='expiry_unverified'
    assert check({'units':[dict(unit,expires_at=now+60)]})['error']=='short_shelf'
    assert not check({'total':11900})['ok']
    assert not run({'sku':'X','execute':True},kit)['ok']
