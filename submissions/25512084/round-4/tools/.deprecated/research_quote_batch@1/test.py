def test(run,kit):
    f=run.__globals__['evaluate']; sku='G12345678'; spec={'sku':sku,'grades':{'A':{'price':3000,'median':3200,'n':1}}}; chain={'market_fee_bps':100,'network_fee_credits':250}; q={'total':1500,'storage':500,'units':[{'sku':sku,'grade':'A','kind':'goods','cost':1000}]}
    r=f(q,spec,chain,200,500,36,0); assert r['net']==780 and r['recommended_qty']==0 and 'thin_evidence' in r['reasons']
    spec['grades']['A']['n']=3; assert f(q,spec,chain,200,500,36,0)['recommended_qty']==1
    q['units'][0].update(kind='food',expires_at=18*3600); r=f(q,spec,chain,200,500,36,0); assert r['effective_price']==2550 and r['recommended_qty']==0 and 'shelf_below_minimum' in r['reasons']
    q['units'][0]['grade']='C'; assert f(q,spec,chain,200,500,36,0)['reason']=='no_same_grade_evidence'
    assert run({'items':[spec]},kit)['dry_run']
