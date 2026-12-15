import time

def _inv(n):
    now=time.time()
    return [{'unit':'u%d'%i,'sku':'X','grade':'B','category':'식품','expires_at':now+86400*5,'supplied_at':now} for i in range(n)]

def _q(total,left=86400*5,cat='식품'):
    now=time.time()
    u={'unit':'uQ','sku':'X','grade':'B','category':cat,'expires_at':now+left,'supplied_at':now}
    return {'quote':'Q-%d'%total,'units':[u],'total':total,'pay':{'to':'0xabc','data':'0xdead','wei':str(total*10**15)}}

def test(run,kit):
    b=dict(sku='X',grade='B',sale_price=8500)
    r=run(dict(b,_inventory_override=_inv(3),_quote_override=_q(7700)),kit)
    assert r.get('ok') is False,r
    assert r.get('reason') in ('cost_above_cap','profit_too_low_net'),r
    r2=run(dict(b,_inventory_override=_inv(3),_quote_override=_q(7700),execute=True),kit)
    assert r2.get('ok') is False,r2
    r3=run(dict(b,_inventory_override=_inv(3),_quote_override=_q(4000)),kit)
    assert r3.get('ok') is True and r3.get('dry_run'),r3
    assert abs(r3['profit']-(8500-85-210-4000-500-0.24))<1e-6,r3
    r4=run(dict(b,_inventory_override=_inv(33),_quote_override=_q(4000)),kit)
    assert r4.get('ok') is False and r4.get('reason')=='max_units' and r4.get('current')==33,r4
    r5=run(dict(b,_inventory_override=_inv(19),_quote_override=_q(4000)),kit)
    assert r5.get('ok') is True,r5
    r6=run(dict(b,_inventory_override=_inv(1),_quote_override=_q(4000,left=3600)),kit)
    assert r6.get('ok') is False and r6.get('reason')=='shelf_too_short',r6
    return True
