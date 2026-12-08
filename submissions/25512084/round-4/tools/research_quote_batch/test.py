def test(run,kit):
    f=run.__globals__['evaluate']; sku='G5e1cf31d'; spec={'sku':sku,'grades':{'B':{'price':7990,'median':8340,'n':10}}}; chain={'market_fee_bps':100,'network_fee_credits':420}; u={'sku':sku,'grade':'B','kind':'food','cost':6081,'expires_at':50*3600}; q={'total':6081,'units':[u]}
    r=f(q,spec,chain,500,500,36,0); assert (r['net_before_future_storage'],r['projected_storage'],r['net'],r['recommended_qty'])==(910,730,180,0)
    assert f(q,spec,chain,500,500,36,0,12)['recommended_qty']==1
    u['expires_at']=12*3600; assert 'shelf_below_minimum' in f(q,spec,chain,500,500,36,0)['reasons']
    u.update(kind='goods',expires_at=None); assert f(q,spec,chain,500,500,36,0)['projected_storage']==1460
    u['grade']='C'; assert f(q,spec,chain,500,500,36,0)['reason']=='no_same_grade_evidence'
    assert run({'items':[spec]},kit)=={'results':[],'dry_run':True}
