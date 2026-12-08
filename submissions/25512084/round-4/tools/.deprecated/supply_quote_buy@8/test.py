import httpx,time

class R:
    def __init__(self,b):
        self.status_code=200;self._b=b
    def json(self):return self._b

def _u(i,left=86400*5):
    now=time.time()
    return {'unit':'u%d'%i,'sku':'X','grade':'B','category':'식품','expires_at':now+left,'supplied_at':now}

def _q(total,left=86400*5):
    return {'quote':'Q%d'%total,'units':[_u(999,left)],'total':total,'pay':{'to':'0xabc','data':'0xdead','wei':str(total*10**15)}}

def _mock(units,tc,per=10):
    def g(url,params=None,headers=None,timeout=None):
        pg=int((params or {}).get('page',1))
        st=(pg-1)*per
        return R({'data':{'total_count':tc,'items':units[st:st+per]}})
    return g

def test(run,kit):
    orig=httpx.get
    b={'sku':'X','grade':'B','sale_price':8500}
    try:
        httpx.get=_mock([_u(i) for i in range(33)],33)
        r=run(dict(b,_quote_override=_q(4000)),kit)
        assert r.get('ok') is False and r.get('reason')=='max_units' and r.get('current')==33,r
        httpx.get=_mock([_u(i) for i in range(12)],12)
        r=run(dict(b,_quote_override=_q(4000)),kit)
        assert r.get('ok') is True and r.get('units_before')==12,r
        httpx.get=_mock([_u(i) for i in range(33)],40)
        r=run(dict(b,_quote_override=_q(4000)),kit)
        assert r.get('ok') is False and r.get('reason')=='inventory_unavailable',r
    finally:
        httpx.get=orig
    r=run(dict(b,_inventory_override=[_u(i) for i in range(3)],_quote_override=_q(7700)),kit)
    assert r.get('ok') is False and r.get('reason') in ('cost_above_cap','profit_too_low_net'),r
    r2=run(dict(b,_inventory_override=[_u(i) for i in range(3)],_quote_override=_q(7700),execute=True),kit)
    assert r2.get('ok') is False,r2
    r3=run(dict(b,_inventory_override=[_u(i) for i in range(3)],_quote_override=_q(4000)),kit)
    assert r3.get('ok') is True and r3.get('dry_run') is True,r3
    r6=run(dict(b,_inventory_override=[_u(i) for i in range(1)],_quote_override=_q(4000,left=3600)),kit)
    assert r6.get('ok') is False and r6.get('reason')=='shelf_too_short',r6
    return True
