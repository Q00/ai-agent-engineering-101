import httpx,time

class R:
    status_code=200
    def __init__(self,data):self.data=data
    def json(self):return self.data

def u(i,kind='food',left=86400*3):
    now=time.time()
    return dict(unit='u'+str(i),sku='X',grade='B',kind=kind,category='이미용>개인위생용품>티슈/면봉/데오란트',expires_at=None if left is None else now+left,supplied_at=now)

def test(run,kit):
    def call(unit,total=4000,sale=8500,inv=(),**extra):
        quote=dict(quote='q-v9-'+str(total),units=[unit],total=total,pay=dict(to='0xabc',data='0xdead',wei=str(total*10**15)))
        return run(dict(sku='X',grade='B',sale_price=sale,_inventory_override=inv,_quote_override=quote,**extra),kit)
    t=u(200,'goods',None)
    r=call(t,11481,16935)
    assert r['ok'] and r['dry_run'] and r['profit']==1778,r
    assert call(t,11481,15000)['reason']=='cost_above_cap'
    assert call(u(200,'food',None))['reason']=='food_no_expiry_not_buyable'
    t.pop('expires_at')
    assert call(t)['reason']=='food_no_expiry_not_buyable'
    assert call(u(200,None,None))['reason']=='food_no_expiry_not_buyable'
    assert call(u(200,'food',3600))['reason']=='shelf_too_short'
    assert call(u(200,'food',float('nan')))['reason']=='shelf_too_short'
    assert call(u(200),qty=2)['reason']=='only_one_unit_supported'
    assert call(u(200),inv=[u(i) for i in range(20)])['reason']=='max_units'
    assert call(u(200))['ok']
    old=httpx.get
    try:
        def inventory(n,tc):
            rows=[u(i) for i in range(n)]
            return lambda url,params,**kw:R({'data':{'total_count':tc,'items':rows[(params['page']-1)*10:params['page']*10]}})
        httpx.get=inventory(12,12)
        assert call(u(200),inv=None)['units_before']==12
        httpx.get=inventory(33,33)
        assert call(u(200),inv=None)['reason']=='max_units'
        httpx.get=inventory(12,13)
        assert call(u(200),inv=None)['reason']=='inventory_unavailable'
    finally:httpx.get=old
    return True
